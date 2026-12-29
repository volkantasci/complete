# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class InvoiceReminderReport(models.AbstractModel):
    """Payment reminder letter for one or more customer invoices."""

    _name = "report.complete_account_followup.invoice_reminder_document"
    _description = "Invoice Payment Reminder"

    @api.model
    def _get_report_values(self, docids, data=None):
        moves = self.env["account.move"].browse(docids)
        data = data or {}
        return {
            "doc_ids": docids,
            "doc_model": "account.move",
            "docs": moves,
            "company": self.env.company,
            "report_date": fields.Date.context_today(self),
            "reminder_body": data.get("body", ""),
            "currency": self.env.company.currency_id,
        }
