# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Bank journal ISO 20022 pain.008 schema selector and pending-collection counter."""

from odoo import _, api, fields, models

from .sepa_utils import PAIN_008_02, PAIN_008_08

_PAIN_VERSION_OPTIONS = [
    (PAIN_008_02, "Default (Pain 008.001.02)"),
    (PAIN_008_08, "Updated 2023 (Pain 008.001.08)"),
]


class AccountJournal(models.Model):
    _inherit = "account.journal"

    debit_sepa_pain_version = fields.Selection(
        _PAIN_VERSION_OPTIONS,
        "SEPA Pain version",
        required=True,
        default=PAIN_008_02,
        help="ISO 20022 Customer Direct Debit Initiation schema applied by this bank journal.",
    )
    is_sepa_zone = fields.Boolean(compute="_compute_is_sepa_zone", string="In SEPA Zone")
    sdd_payments_to_send_number = fields.Integer(
        compute="_compute_sdd_payments_to_send_number", string="Pending SDD Collections"
    )

    @api.depends(
        "company_id.account_fiscal_country_id",
        "company_id.country_id",
        "inbound_payment_method_line_ids.code",
    )
    def _compute_is_sepa_zone(self):
        zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        zone_ids = frozenset(zone.country_ids.ids) if zone else frozenset()
        sdd_set = frozenset(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for jnl in self:
            company_countries = jnl.company_id.account_fiscal_country_id | jnl.company_id.country_id
            uses_sdd = any(ln.code in sdd_set for ln in jnl.inbound_payment_method_line_ids)
            jnl.is_sepa_zone = uses_sdd or any(ctry.id in zone_ids for ctry in company_countries)

    def _sdd_pending_payments_domain(self):
        sdd_list = list(self.env["account.payment.method"]._get_sdd_payment_method_code())
        return [
            ("payment_method_code", "in", sdd_list),
            ("payment_type", "=", "inbound"),
            ("journal_id", "in", self.ids),
            ("state", "in", ("paid", "reconciled")),
            ("is_sent", "=", False),
            ("is_matched", "=", False),
        ]

    def _compute_sdd_payments_to_send_number(self):
        banks = self.filtered(lambda j: j.type == "bank")
        totals = {}
        if banks:
            grouped = self.env["account.payment"]._read_group(
                banks._sdd_pending_payments_domain(), groupby=["journal_id"], aggregates=["__count"]
            )
            totals = {jnl.id: qty for jnl, qty in grouped}
        for jnl in self:
            jnl.sdd_payments_to_send_number = totals.get(jnl.id, 0)

    def _fill_bank_cash_dashboard_data(self, dashboard_data):
        super()._fill_bank_cash_dashboard_data(dashboard_data)
        for jnl in self.filtered(lambda j: j.type == "bank" and j.id in dashboard_data):
            dashboard_data[jnl.id]["sdd_payments_to_send_number"] = jnl.sdd_payments_to_send_number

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
                "default_partner_type": "customer",
                "default_payment_type": "inbound",
            },
        }
