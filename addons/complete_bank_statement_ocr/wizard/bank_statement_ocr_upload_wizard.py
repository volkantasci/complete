# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Batch PDF/image upload and OCR dispatch wizard for bank statements."""

from __future__ import annotations

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class CompleteBankStatementOcrUploadWizard(models.TransientModel):
    _name = "complete.bank.statement.ocr.upload.wizard"
    _description = "Upload & Digitize Bank Statements (OCR)"

    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank Journal",
        domain="[('company_id', '=', company_id), ('type', '=', 'bank')]",
        required=True,
        default=lambda self: self._default_journal_id(),
    )
    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="PDF / Image Statements",
        required=True,
    )
    auto_digitize = fields.Boolean(
        string="Start OCR Immediately",
        default=True,
    )

    @api.model
    def _default_journal_id(self):
        return self.env["account.journal"].search(
            [("company_id", "=", self.env.company.id), ("type", "=", "bank")],
            limit=1,
        )

    def action_upload_and_digitize(self):
        """Create one draft bank statement per uploaded file and optionally start OCR."""
        self.ensure_one()
        if not self.attachment_ids:
            raise UserError(_("Please upload at least one PDF or image file."))

        statements = self.env["account.bank.statement"]
        for att in self.attachment_ids:
            statement = (
                self.env["account.bank.statement"]
                .with_context(from_statement_view=True, skip_check_amounts_currencies=True)
                .create(
                    {
                        "journal_id": self.journal_id.id,
                        "company_id": self.company_id.id,
                        "is_statement_posted": False,
                    }
                )
            )
            attachment = att.copy({"res_model": "account.bank.statement", "res_id": statement.id})
            statement.write({"attachment_ids": [Command.link(attachment.id)]})
            if self.auto_digitize:
                statement.action_ocr_digitize()
            statements |= statement

        if len(statements) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("Digitized Bank Statement"),
                "res_model": "account.bank.statement",
                "res_id": statements.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Digitized Bank Statements"),
            "res_model": "account.bank.statement",
            "domain": [("id", "in", statements.ids)],
            "view_mode": "list,form",
            "target": "current",
        }
