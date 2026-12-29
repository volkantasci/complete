# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MutabakatReport(models.AbstractModel):
    """Cari Hesap Mutabakat Formu (TTK m. 94 balance confirmation).

    Lists the open receivable items of each partner and computes the balance to
    be confirmed; the confirmation box and the 30-day statement wording follow the
    Turkish Commercial Code article 94.
    """

    _name = "report.complete_account_followup.mutabakat_report_document"
    _description = "Cari Hesap Mutabakat Formu"

    @api.model
    def _get_report_values(self, docids, data=None):
        partners = self.env["res.partner"].browse(docids)
        company = self.env.company
        partner_rows = {}
        for partner in partners:
            lines = self.env["account.move.line"].search(
                partner._followup_receivable_domain(company)
            )
            partner_rows[partner.id] = {
                "partner": partner,
                "lines": lines.sorted(lambda line: (line.date, line.id)),
                "balance": sum(lines.mapped("amount_residual")),
                "due": partner.followup_total_due,
                "overdue": partner.followup_total_overdue,
            }
        return {
            "doc_ids": docids,
            "doc_model": "res.partner",
            "docs": partners,
            "company": company,
            "report_date": fields.Date.context_today(self),
            "partner_rows": partner_rows,
            "currency": company.currency_id,
        }
