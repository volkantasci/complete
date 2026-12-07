# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models

from .sepa_utils import PAIN_008_02, PAIN_008_08


class AccountJournal(models.Model):
    _inherit = "account.journal"

    debit_sepa_pain_version = fields.Selection(
        selection=[
            (PAIN_008_02, "Default (Pain 008.001.02)"),
            (PAIN_008_08, "Updated 2023 (Pain 008.001.08)"),
        ],
        string="SEPA Pain version",
        required=True,
        default=PAIN_008_02,
        help="ISO 20022 Customer Direct Debit Initiation schema version for this bank journal.",
    )
    is_sepa_zone = fields.Boolean(
        compute="_compute_is_sepa_zone",
    )
    sdd_payments_to_send_number = fields.Integer(
        compute="_compute_sdd_payments_to_send_number",
    )

    @api.depends(
        "company_id.account_fiscal_country_id",
        "company_id.country_id",
        "inbound_payment_method_line_ids.code",
    )
    def _compute_is_sepa_zone(self):
        sepa_zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        sepa_ids = set(sepa_zone.country_ids.ids) if sepa_zone else set()
        sdd_codes = set(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for journal in self:
            countries = journal.company_id.account_fiscal_country_id | journal.company_id.country_id
            has_sdd = any(ln.code in sdd_codes for ln in journal.inbound_payment_method_line_ids)
            journal.is_sepa_zone = bool(has_sdd or any(c.id in sepa_ids for c in countries))

    def _sdd_pending_payments_domain(self):
        codes = self.env["account.payment.method"]._get_sdd_payment_method_code()
        return [
            ("journal_id", "in", self.ids),
            ("payment_type", "=", "inbound"),
            ("payment_method_code", "in", list(codes)),
            ("state", "in", ("paid", "reconciled")),
            ("is_sent", "=", False),
            ("is_matched", "=", False),
        ]

    def _compute_sdd_payments_to_send_number(self):
        bank_journals = self.filtered(lambda j: j.type == "bank")
        counts = {}
        if bank_journals:
            rows = self.env["account.payment"]._read_group(
                bank_journals._sdd_pending_payments_domain(),
                groupby=["journal_id"],
                aggregates=["__count"],
            )
            counts = {journal.id: cnt for journal, cnt in rows}
        for journal in self:
            journal.sdd_payments_to_send_number = counts.get(journal.id, 0)

    def _fill_bank_cash_dashboard_data(self, dashboard_data):
        super()._fill_bank_cash_dashboard_data(dashboard_data)
        for journal in self.filtered(lambda j: j.type == "bank"):
            if journal.id in dashboard_data:
                dashboard_data[journal.id]["sdd_payments_to_send_number"] = (
                    journal.sdd_payments_to_send_number
                )

    def open_sdd_payments(self):
        self.ensure_one()
        return {
            "name": _("Direct Debit Payments to Collect"),
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "list,form,kanban",
            "domain": self._sdd_pending_payments_domain(),
            "context": {
                "default_journal_id": self.id,
                "default_payment_type": "inbound",
                "default_partner_type": "customer",
            },
        }
