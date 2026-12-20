# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgCarbonEmissionReport(models.Model,):
    _name = "esg.carbon.emission.report"
    _inherit = ["esg.carbon.emission.report"]

    has_fleet_factor = fields.Boolean(
        string="Employee Commuting",
        compute="_compute_has_fleet_factor",
        search="_search_has_fleet_factor",
    )
    conflicting_emission_ids = fields.Many2many(
        "esg.other.emission",
        string="Conflicting Emissions",
        compute="_compute_conflicting_emission_ids",
    )

    @api.model
    def _get_commuting_factor(self):
        return self.env.ref(
            "esg_hr_fleet.employee_commuting_factor", raise_if_not_found=False
        )

    @api.depends("esg_emission_factor_id",)
    def _compute_has_fleet_factor(self,):
        factor = self._get_commuting_factor()
        for row in self:
            row.has_fleet_factor = bool(
                factor and row.esg_emission_factor_id == factor
            )

    @api.model
    def _search_has_fleet_factor(self, operator, value,):
        factor = self._get_commuting_factor()
        if operator in ("in", "not in"):
            try:
                values = set(value)
            except TypeError:
                values = {value}
            if True in values and False in values:
                return []
            want = (True in values) if operator == "in" else (False in values)
        else:
            want = bool(value) if operator in ("=", "==") else not bool(value)
        if not factor:
            return [] if not want else [("id", "=", 0)]
        return [("esg_emission_factor_id", "=" if want else "!=", factor.id)]

    @api.depends("date", "date_end", "company_id", "esg_emission_factor_id")
    def _compute_conflicting_emission_ids(self,):
        factor = self._get_commuting_factor()
        Other = self.env["esg.other.emission"]
        for row in self:
            if (
                row.id
                and row.id > 0
                and factor
                and row.esg_emission_factor_id == factor
                and row.date
                and row.date_end
                and row.company_id
            ):
                other = Other.browse(row.id).exists()
                row.conflicting_emission_ids = (
                    other.conflicting_emission_ids if other else Other
                )
            else:
                row.conflicting_emission_ids = Other

    def _get_commuting_quantity(self):
        self.ensure_one()
        if self.id and self.id > 0:
            other = self.env["esg.other.emission"].browse(self.id).exists()
            if other:
                return other._get_commuting_quantity()
        return 0.0

    def action_show_conflicting_emissions(self,):
        self.ensure_one()
        conflicting_ids = self.conflicting_emission_ids.ids
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Conflicting Fleet Emissions"),
            "res_model": "esg.other.emission",
            "view_mode": "list,form",
            "domain": [("id", "in", conflicting_ids)],
            "target": "new",
        }
