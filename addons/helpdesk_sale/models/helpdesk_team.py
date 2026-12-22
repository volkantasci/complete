# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class HelpdeskTeam(models.Model):  # clean-room bridge
    _inherit = "helpdesk.team"

    def _check_sale_timesheet_feature_enabled(self):  # clean-room bridge
        return bool(
            self.env["helpdesk.team"]
            .sudo()
            .search_count(
                [
                    ("active", "=", True),
                    ("use_helpdesk_sale_timesheet", "=", True),
                ]
            )
        )

    def _check_helpdesk_sale_timesheet_group(self):  # clean-room bridge
        feature_group = self.env.ref(
            "helpdesk_sale.group_use_helpdesk_sale_timesheet", raise_if_not_found=False
        )
        helpdesk_user_group = self.env.ref(
            "helpdesk.group_helpdesk_user", raise_if_not_found=False
        )
        if not feature_group or not helpdesk_user_group:
            return
        enabled = self._check_sale_timesheet_feature_enabled()
        implied = helpdesk_user_group.sudo().implied_ids
        if enabled and feature_group not in implied:
            helpdesk_user_group.sudo().write({"implied_ids": [(4, feature_group.id)]})
        elif not enabled and feature_group in implied:
            helpdesk_user_group.sudo().write({"implied_ids": [(3, feature_group.id)]})
            feature_group.sudo().write({"user_ids": [(5, 0, 0)]})

    def _compute_dashboard_counters(self):
        if not self.ids:
            for team in self:
                team.open_ticket_count = 0
                team.unassigned_tickets = 0
                team.urgent_ticket = 0
                team.sla_failed = 0
                team.ticket_closed = 0
                team.success_rate = -1.0
            return
        return super()._compute_dashboard_counters()

    @api.model_create_multi
    def create(self, vals_list):
        teams = super().create(vals_list)  # clean-room bridge
        teams._check_helpdesk_sale_timesheet_group()
        return teams

    def write(self, vals):
        res = super().write(vals)
        if "use_helpdesk_sale_timesheet" in vals or "active" in vals:
            self._check_helpdesk_sale_timesheet_group()
        return res
