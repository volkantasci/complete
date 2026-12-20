# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

from .account_account import ESG_VALID_ACCOUNT_TYPES


class AccountMoveEsg(models.Model):
    _inherit = "account.move"

    esg_emissions_value = fields.Float(
        string="Emissions (kgCO2e)",
        compute="_compute_esg_emissions_value",
        digits="Carbon Emissions",
    )
    esg_show_emissions_button = fields.Boolean(
        string="Show Carbon Emissions", compute="_compute_esg_show_emissions_button"
    )

    @api.depends("line_ids.esg_emissions_value")
    def _compute_esg_emissions_value(self,):
        for move in self:
            move.esg_emissions_value = sum(move.line_ids.mapped("esg_emissions_value"))

    @api.depends("state", "line_ids.account_id.account_type")
    def _compute_esg_show_emissions_button(self,):
        for move in self:
            move.esg_show_emissions_button = (bool(
                move.state == "posted"
                and any(
                    line.account_id.account_type in ESG_VALID_ACCOUNT_TYPES
                    for line in move.line_ids
                )
            ))

    def action_view_move_emissions(self,):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Carbon Emissions"),
            "res_model": "esg.carbon." "emission.report",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("move_id", "=", self.id)],
        }

    def _post(self, soft=True):
        result = super()._post(soft=(soft))
        for move in self.filtered(lambda m: m.state == "posted"):
            lines = move.line_ids.filtered(
                lambda line: (
                    line.account_id
                    and line.account_id.account_type in ESG_VALID_ACCOUNT_TYPES
                    and line.display_type
                    not in ("line_section", "line_subsection", "line_note")
                )
            )
            if lines:
                lines._assign_factors_to_move_lines()
        return result

    def copy(self, default=None):
        old_lines = self.line_ids.sorted("id")
        old_factors = [line.esg_emission_factor_id.id or False for line in old_lines]
        new_move = super().copy(default=default)
        if any(old_factors):
            new_lines = new_move.line_ids.sorted("id")
            if len(new_lines) == len(old_factors):
                for new_line, factor_id in zip(new_lines, old_factors, strict=False):
                    if factor_id and not new_line.esg_emission_factor_id:
                        new_line.with_context(esg_skip_rule_learning=True).write(
                            {"esg_emission_factor_id": factor_id}
                        )
        return new_move
