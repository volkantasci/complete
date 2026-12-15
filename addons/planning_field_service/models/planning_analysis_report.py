# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServicePlanningAnalysisReport(models.Model):
    _inherit = "planning.analysis.report"  # analysis columns

    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer", readonly=True)
    partner_zip = fields.Char(string="ZIP", readonly=True)
    partner_city = fields.Char(string="City", readonly=True)
    partner_street = fields.Char(string="Street", readonly=True)
    partner_street2 = fields.Char(string="Street2", readonly=True)
    partner_country_id = fields.Many2one(  # customer country
        "res.country",
        string="Country",
        readonly=True,
    )
    partner_state_id = fields.Many2one(
        comodel_name="res.country.state", string="State", readonly=True
    )
    priority = fields.Selection(
        [
            ("0", "Low"),
            ("1", "Medium"),
            ("2", "High"),
            ("3", "Urgent"),
        ],
        string="Priority",
        readonly=True,
    )

    def init(self):
        self.env.cr.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'planning_slot' AND column_name = 'partner_id'"
        )
        if not self.env.cr.fetchone():
            return
        return super().init()

    def _select(self) -> str:
        return (
            super()._select()
            + ", s.partner_id AS partner_id"
            + ", p.zip AS partner_zip"
            + ", p.city AS partner_city"
            + ", p.street AS partner_street"
            + ", p.street2 AS partner_street2"
            + ", p.country_id AS partner_country_id"
            + ", p.state_id AS partner_state_id"
            + ", s.priority AS priority"
        )

    def _join(self) -> str:
        return super()._join() + " LEFT JOIN res_partner p ON p.id = s.partner_id"

    def _group_by(self) -> str:
        # Complete's base planning.analysis.report is one row per shift with
        # no GROUP BY; adding one here would conflict with aggregations that
        # other installed bridges rely on.
        return super()._group_by()
