# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as odoo_fields


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    company_country_id = odoo_fields.Many2one(
        "res.country",
        related="company_id.account_fiscal_country_id",
        string="Fiscal Country",
        readonly=True,
    )
    intrastat_default_invoice_transaction_code_id = odoo_fields.Many2one(
        related="company_id.intrastat_default_invoice_transaction_code_id",
        readonly=False,
    )
    intrastat_default_refund_transaction_code_id = odoo_fields.Many2one(
        related="company_id.intrastat_default_refund_transaction_code_id",
        readonly=False,
    )
    intrastat_region_id = odoo_fields.Many2one(
        related="company_id.intrastat_region_id",
        readonly=False,
        domain=[("type", "=", "region")],
    )
    intrastat_default_transport_mode_id = odoo_fields.Many2one(
        related="company_id.intrastat_default_transport_mode_id",
        readonly=False,
        domain=[("type", "=", "transport")],
    )
    has_country_regions = odoo_fields.Boolean(compute="_compute_has_country_regions")

    @api.depends("company_country_id")
    def _compute_has_country_regions(
        self,
    ):
        Code = self.env["account.intrastat.code"]
        for record in self:
            country = record.company_country_id or record.company_id.country_id
            record.has_country_regions = bool(
                country
                and Code.search_count([("type", "=", "region"), ("country_id", "=", country.id)])
            )
