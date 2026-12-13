# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class CompleteIso20022PartnerBank(models.Model):
    _inherit = "res.partner.bank"

    is_third_party = fields.Boolean(
        string="Third-Party Account",
        compute="_compute_is_third_party",
        store=True,
        readonly=False,
        help="The bank account holder is a third party, not the "
             "partner owning the bank account.",
    )
    third_party_beneficiary_id = fields.Many2one(
        comodel_name="res.partner",
        string="Third-Party Beneficiary",
        ondelete="set null",
        help="Beneficiary partner when the account holder is a third party.",
    )
    partner_name = fields.Char(
        related="partner_id.name",
        string="Account Holder Name",
    )

    @api.depends("holder_name", "partner_id.name")
    def _compute_is_third_party(self) -> None:
        for account in self:
            if account.holder_name and account.partner_id.name and \
                    account.holder_name != account.partner_id.name:
                # Holder differs from partner name: keep any manually set
                # value, Odoo only recomputes on change of depends.
                continue
            account.is_third_party = False