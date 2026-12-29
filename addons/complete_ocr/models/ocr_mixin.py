# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Reusable OCR digitization mixin for Odoo models."""

from __future__ import annotations

import base64
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import _, fields, models
from odoo.exceptions import UserError

SUPPORTED_OCR_MIMETYPES = frozenset(
    {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
        "image/tiff",
    }
)
MAX_OCR_DOCUMENTS = 5


class CompleteOcrMixin(models.AbstractModel):
    _name = "complete.ocr.mixin"
    _description = "Complete Document OCR Mixin"

    ocr_state = fields.Selection(
        selection=[
            ("no_extract", "Not Digitized"),
            ("processing", "OCR Processing"),
            ("done", "Digitized"),
            ("error", "OCR Error"),
        ],
        string="OCR Status",
        default="no_extract",
        copy=False,
        readonly=True,
    )
    ocr_job_id = fields.Many2one(
        "complete.ocr.job",
        string="Last OCR Job",
        copy=False,
        readonly=True,
        ondelete="set null",
    )
    ocr_error = fields.Text(string="OCR Error", copy=False, readonly=True)

    def _ocr_doc_type(self) -> str:
        raise NotImplementedError("Subclasses must return an OCR document type.")

    def _ocr_can_digitize(self) -> bool:
        return True

    def _ocr_get_attachments(self):
        self.ensure_one()
        attachments = self.env["ir.attachment"].search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("type", "=", "binary"),
            ],
            order="id desc",
        )
        supported_exts = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")
        supported = attachments.filtered(
            lambda att: (att.mimetype or "").lower() in SUPPORTED_OCR_MIMETYPES
            or (att.name or "").lower().endswith(supported_exts)
        )
        if (
            not supported
            and "message_main_attachment_id" in self._fields
            and self.message_main_attachment_id
        ):
            supported = self.message_main_attachment_id
        return supported[:MAX_OCR_DOCUMENTS]

    @staticmethod
    def _ocr_selected(result: dict[str, Any], key: str, default: Any = None) -> Any:
        entry = result.get(key)
        if isinstance(entry, dict):
            selected = entry.get("selected_value")
            if isinstance(selected, dict) and selected.get("content") not in (None, ""):
                return selected["content"]
            if entry.get("content") not in (None, ""):
                return entry["content"]
        elif entry not in (None, ""):
            return entry
        extraction = result.get("extraction")
        if isinstance(extraction, dict) and extraction.get(key) not in (None, ""):
            return extraction[key]
        return default

    @staticmethod
    def _ocr_selected_list(result: dict[str, Any], key: str) -> list:
        """Return a plain list payload (such as statement_lines) from an OCR result."""
        value = result.get(key)
        if value is None:
            extraction = result.get("extraction")
            if isinstance(extraction, dict):
                value = extraction.get(key)
        return value if isinstance(value, list) else []

    @staticmethod
    def _ocr_parse_float(value: Any, default: float = 0.0) -> float:
        if value is None or value == "":
            return default
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip().replace(" ", "")
        if "," in text and "." in text:
            text = text.replace(".", "").replace(",", ".")
        elif "," in text:
            text = text.replace(",", ".")
        text = re.sub(r"[^0-9.\-]", "", text)
        try:
            return float(text)
        except ValueError:
            return default

    @staticmethod
    def _ocr_parse_date(value: Any):
        if not value:
            return False
        text = str(value).strip()[:10]
        try:
            return fields.Date.to_date(text)
        except (TypeError, ValueError):
            return False

    def _ocr_apply_result(self, result: dict[str, Any], job=None) -> None:
        """Default hook: log completion summary to chatter if supported."""
        self.ensure_one()
        if hasattr(self, "message_post"):
            self.message_post(
                body=Markup("<p>%s</p>") % escape(_("Document OCR completed.")),
                subtype_xmlid="mail.mt_note",
            )

    def action_ocr_digitize(self):
        """Submit attached PDF/image documents to Complete AI Gateway for OCR."""
        gateway = self.env["complete.ai.gateway"]
        webhook_base = gateway._get_webhook_base_url()
        webhook_url = f"{webhook_base}/complete_ocr/request_done" if webhook_base else None
        created_jobs = self.env["complete.ocr.job"]

        for record in self:
            if not record._ocr_can_digitize():
                raise UserError(_("This record cannot be digitized in its current state."))
            attachments = record._ocr_get_attachments()
            if not attachments:
                raise UserError(
                    _("Attach at least one PDF or image file before running OCR digitization.")
                )
            documents_b64: list[str] = []
            for att in attachments:
                raw_bytes = bytes(att.raw) if att.raw else b""
                if raw_bytes:
                    documents_b64.append(base64.b64encode(raw_bytes).decode("ascii"))
            if not documents_b64:
                raise UserError(_("Attached files are empty and cannot be digitized."))

            doc_type = record._ocr_doc_type()
            response = gateway.ocr_parse(
                doc_type,
                documents_b64,
                webhook_url=webhook_url,
                res_model=record._name,
                res_id=record.id,
            )
            token = response.get("document_token")
            if response.get("status") != "success" or not token:
                err = str(response.get("error") or _("OCR gateway did not return a job token."))
                record.write({"ocr_state": "error", "ocr_error": err})
                raise UserError(err)

            company_id = (
                record.company_id.id
                if "company_id" in record._fields and record.company_id
                else self.env.company.id
            )
            job = self.env["complete.ocr.job"].sudo().create(
                {
                    "name": attachments[0].name or f"{doc_type}:{record.display_name}",
                    "company_id": company_id,
                    "user_id": self.env.uid,
                    "doc_type": doc_type,
                    "res_model": record._name,
                    "res_id": record.id,
                    "attachment_id": attachments[0].id,
                    "document_token": token,
                    "state": "processing",
                }
            )
            record.write(
                {
                    "ocr_state": "processing",
                    "ocr_job_id": job.id,
                    "ocr_error": False,
                }
            )
            created_jobs |= job
        return created_jobs

    def action_ocr_refresh(self):
        """Poll the gateway immediately for the latest OCR job on selected records."""
        for record in self:
            if not record.ocr_job_id:
                raise UserError(_("No OCR job is linked to this record yet."))
            record.ocr_job_id.action_poll_result()
        return True
