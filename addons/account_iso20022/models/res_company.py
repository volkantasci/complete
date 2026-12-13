# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models

from .iso20022_text import epc_sanitize_text


class ResCompany(models.Model):
    _inherit = "res.company"

    iso20022_orgid_id = fields.Char(
        string="Organization Identification",
        size=35,
        copy=False,
        compute="_compute_iso20022_orgid",
        store=True,
        readonly=False,
        help="Unique and unambiguous identification of the "
             "originator of the credit transfer.",
    )
    iso20022_orgid_issr = fields.Char(
        string="Organization Identification Issuer",
        size=35,
        copy=False,
        compute="_compute_iso20022_orgid",
        store=True,
        readonly=False,
    )
    iso20022_initiating_party_name = fields.Char(
        string="Initiating Party Name",
        size=70,
        copy=False,
        help="Name of the party initiating the credit transfer. "
             "Limited to EPC latin characters.",
    )
    iso20022_lei = fields.Char(
        related="partner_id.iso20022_lei",
        string="LEI",
        readonly=False,
    )

    @api.depends("partner_id.vat", "country_id")
    def _compute_iso20022_orgid(self):
        for company in self:
            if company.country_id.code == "BE":
                if not company.iso20022_orgid_id:
                    vat = company.partner_id.vat or ""
                    digits = "".join(c for c in vat if c.isdigit())
                    if digits:
                        company.iso20022_orgid_id = digits
                if not company.iso20022_orgid_issr:
                    company.iso20022_orgid_issr = "KBO-BCE"

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        for company in companies:
            if not company.iso20022_initiating_party_name:
                name = company.partner_id.name
                if name:
                    company.iso20022_initiating_party_name = \
                        epc_sanitize_text(name, max_length=70)
        return companies