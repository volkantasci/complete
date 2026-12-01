# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class DigestDigest(models.Model):
    _inherit = "digest.digest"

    kpi_helpdesk_tickets_closed = fields.Boolean(string="Tickets Closed")
    kpi_helpdesk_tickets_closed_value = fields.Integer(
        string="Closed Tickets",
        compute="_compute_kpi_helpdesk_tickets_closed_value",
    )

    def _compute_kpi_helpdesk_tickets_closed_value(self):
        self._raise_if_not_member_of("helpdesk.group_helpdesk_user")
        self._calculate_kpi(
            "helpdesk.ticket",
            "kpi_helpdesk_tickets_closed_value",
            date_field="close_date",
            additional_domain=[("stage_id.fold", "=", True)],
        )

    @api.model
    def _get_kpi_custom_settings(self, company, user):
        res = super()._get_kpi_custom_settings(company, user)
        menu = self.env.ref("helpdesk.menu_helpdesk_root_main", raise_if_not_found=False)
        menu_suffix = f"?menu_id={menu.id}" if menu else ""
        res["kpi_action"]["kpi_helpdesk_tickets_closed"] = (
            f"helpdesk.helpdesk_team_dashboard_action_main{menu_suffix}"
        )
        res["kpi_sequence"]["kpi_helpdesk_tickets_closed"] = 8500
        return res
