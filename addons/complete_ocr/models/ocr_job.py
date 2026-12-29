# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Persistent OCR job tracker with webhook handling and cron polling."""

from __future__ import annotations

import json
import logging
from typing import Any

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class CompleteOcrJob(models.Model):
    _name = "complete.ocr.job"
    _description = "Document OCR Job"
    _order = "id desc"

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Requested By",
        default=lambda self: self.env.user,
    )
    doc_type = fields.Selection(
        selection=[
            ("invoice", "Invoice / Vendor Bill"),
            ("expense", "Expense Receipt"),
            ("applicant", "Applicant CV / Resume"),
            ("bank_statement", "Bank Statement"),
        ],
        required=True,
        index=True,
    )
    res_model = fields.Char(string="Record Model", required=True, index=True)
    res_id = fields.Integer(string="Record ID", required=True, index=True)
    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Primary Attachment",
        ondelete="set null",
    )
    document_token = fields.Char(index=True, readonly=True)
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("processing", "Processing"),
            ("done", "Completed"),
            ("error", "Error"),
        ],
        default="draft",
        required=True,
        index=True,
    )
    extracted_json = fields.Text(string="Extracted Payload", readonly=True)
    full_text = fields.Text(string="OCR Full Text", readonly=True)
    error_message = fields.Text(readonly=True)
    completed_at = fields.Datetime(readonly=True)

    def _get_target_record(self):
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return None
        return self.env[self.res_model].browse(self.res_id).exists()

    def _sync_target_state(self, state: str, error_message: str = "") -> None:
        self.ensure_one()
        target = self._get_target_record()
        if not target or "ocr_state" not in target._fields:
            return
        vals: dict[str, Any] = {
            "ocr_state": state,
            "ocr_job_id": self.id,
            "ocr_error": error_message or False,
        }
        target.write(vals)

    def action_poll_result(self) -> bool:
        """Poll odoo-ai-gateway for job completion and apply results to target record."""
        gateway = self.env["complete.ai.gateway"]
        any_completed = False
        for job in self:
            if not job.document_token:
                continue
            try:
                response = gateway.ocr_get_result(
                    job.doc_type,
                    job.document_token,
                    res_model=job.res_model,
                    res_id=job.res_id,
                )
            except Exception as exc:  # noqa: BLE001
                _logger.warning(
                    "OCR apply failed for job %s (%s #%s): %s",
                    job.id,
                    job.res_model,
                    job.res_id,
                    exc,
                    exc_info=True,
                )
                err = str(exc)[:2000]
                job.write({"state": "error", "error_message": err})
                job._sync_target_state("error", err)
                continue

            status = response.get("status")
            if status == "processing":
                continue
            if status != "success":
                err = str(response.get("error") or status or _("OCR failed"))[:2000]
                job.write(
                    {
                        "state": "error",
                        "error_message": err,
                        "completed_at": fields.Datetime.now(),
                    }
                )
                job._sync_target_state("error", err)
                continue

            results = response.get("results") or []
            result = results[0] if isinstance(results, list) and results else {}
            if not isinstance(result, dict):
                result = {}
            full_text = str(result.get("full_text_annotation") or "")

            target = job._get_target_record()
            try:
                if target and hasattr(target, "_ocr_apply_result"):
                    target._ocr_apply_result(result, job=job)
            except Exception as exc:  # noqa: BLE001
                _logger.warning(
                    "OCR apply failed for job %s (%s #%s): %s",
                    job.id,
                    job.res_model,
                    job.res_id,
                    exc,
                    exc_info=True,
                )
                err = str(exc)[:2000]
                job.write(
                    {
                        "state": "error",
                        "extracted_json": json.dumps(result, ensure_ascii=False, indent=2),
                        "full_text": full_text,
                        "error_message": err,
                        "completed_at": fields.Datetime.now(),
                    }
                )
                job._sync_target_state("error", err)
                continue

            job.write(
                {
                    "state": "done",
                    "extracted_json": json.dumps(result, ensure_ascii=False, indent=2),
                    "full_text": full_text,
                    "error_message": False,
                    "completed_at": fields.Datetime.now(),
                }
            )
            job._sync_target_state("done", "")
            any_completed = True
            try:
                gateway.ocr_validate(job.doc_type, job.document_token)
            except Exception:  # noqa: BLE001 - validation acknowledgement is non-fatal
                _logger.debug(
                    "Non-fatal ocr_validate failure for token=%s",
                    job.document_token,
                    exc_info=True,
                )
        return any_completed

    def action_open_target_record(self):
        self.ensure_one()
        target = self._get_target_record()
        if not target:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": target._name,
            "res_id": target.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.model
    def handle_webhook_token(self, token: str) -> tuple[int, dict[str, Any]]:
        """Process a /complete_ocr/request_done/<token> callback."""
        clean_token = (token or "").strip()
        if not clean_token:
            return 400, {"status": "missing_token"}
        job = self.sudo().search(
            [("document_token", "=", clean_token)],
            order="id desc",
            limit=1,
        )
        if not job:
            return 404, {"status": "not_found"}
        if job.state == "done":
            return 200, {"status": "already_done", "job_id": job.id}
        job.with_company(job.company_id).action_poll_result()
        return 200, {"status": job.state, "job_id": job.id}

    @api.model
    def _cron_poll_processing_jobs(self, limit: int = 25) -> int:
        """Scheduled fallback poller when webhook callbacks are unreachable."""
        jobs = self.sudo().search(
            [("state", "=", "processing"), ("document_token", "!=", False)],
            order="id asc",
            limit=limit,
        )
        completed = 0
        for job in jobs:
            if job.with_company(job.company_id).action_poll_result():
                completed += 1
        return completed
