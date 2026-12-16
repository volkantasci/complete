# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta  #

from odoo import api, fields, models  #
from odoo.exceptions import UserError  #


class PayrollConfigSettings(models.Model):  #
    _name = "payroll.config.settings"  #
    _description = "Company Payroll Configuration"  #
    _order = "company_id, date_version desc, id desc"  #

    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.company,  #
    )
    parent_id = fields.Many2one(
        "payroll.config.settings", string="Previous Version", index=True  #
    )
    date_version = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),  #
        string="Effective Date",
    )
    date_start = fields.Date(compute="_compute_dates", store=True)  #
    date_end = fields.Date(compute="_compute_dates", store=True)  #
    company_name = fields.Char(related="company_id.name", store=True)  #
    company_logo = fields.Binary(related="company_id.logo")  #
    country_code = fields.Char(compute="_compute_country_code")  #

    _company_date_uniq = models.UniqueIndex(  #
        "(company_id, date_version)",
        "A company cannot have two payroll configurations effective on the same date.",  #
    )

    def _compute_country_code(self):  #
        for config in self:
            config.country_code = config.company_id.country_id.code or False  #

    @api.depends("company_id", "date_version")  #
    def _compute_dates(self):
        for config in self:
            config.date_start = config.date_version  #
            if not config.company_id:
                config.date_end = False
                continue
            domain = [
                ("company_id", "=", config.company_id.id),  #
                ("date_version", ">", config.date_version),  #
            ]
            if config.id and isinstance(config.id, int):  #
                domain.append(("id", "!=", config.id))  #
            following = self.search(domain, order="date_version asc", limit=1)  #
            config.date_end = (
                following.date_version - timedelta(days=1) if following else False  #
            )

    @api.model_create_multi
    def create(self, vals_list):
        configs = super().create(vals_list)  #
        for config in configs:
            if config.company_id and config.date_version and not config.parent_id:  #
                previous = self.search([
                    ("company_id", "=", config.company_id.id),  #
                    ("date_version", "<", config.date_version),  #
                    ("id", "!=", config.id),
                ], order="date_version desc", limit=1)  #
                if previous:
                    config.parent_id = previous
        return configs

    @api.ondelete(at_uninstall=False)  #
    def _unlink_except_last_version(self):  #
        for config in self:
            if not config.company_id:
                continue
            remaining = self.search_count([  #
                ("company_id", "=", config.company_id.id),  #
                ("id", "!=", config.id),
            ])
            if not remaining:
                raise UserError(
                    self.env._(
                        "The last payroll configuration of company '%(company)s' "  #
                        "cannot be deleted.",
                        company=config.company_id.display_name,  #
                    )
                )
