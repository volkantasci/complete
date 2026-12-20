# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResConfigSettingsEsg(models.TransientModel):
    _inherit = "res.config.settings"

    esg_main_company_id = (fields.Many2one(
        "res.company",
        string="Group Reporting Company",
        config_parameter="esg.main_company_id",
        default=lambda self: self.env.company,
    ))
    esg_fiscal_year_date_from = fields.Date(
        string="Fiscal Year Start", compute="_compute_esg_fiscal_year_dates"
    )
    esg_fiscal_year_date_to = fields.Date(
        string="Fiscal Year End", compute="_compute_esg_fiscal_year_dates"
    )
    group_esg_csrd_reporting = fields.Boolean(
        string="Corporate Sustainability Reporting Directive",
        implied_group="esg.group_esg_csrd_reporting",
    )

    @api.depends("esg_main_company_id", "company_id")
    def _compute_esg_fiscal_year_dates(self):
        today = fields.Date.context_today(self)
        for settings in self:
            company = settings.esg_main_company_id or settings.company_id or self.env.company
            fiscal = company.compute_fiscalyear_dates(today)
            settings.esg_fiscal_year_date_from = fiscal.get("date_from")
            settings.esg_fiscal_year_date_to = fiscal.get("date_to")
