# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    scheduled_datetime = fields.Datetime(
        string="Scheduled",
        compute="_compute_scheduled_datetime",
        groups="planning.group_planning_user",
        help="Earliest upcoming shift scheduled for this customer's sales orders.",
    )

    @api.depends("child_ids")
    def _compute_scheduled_datetime(self) -> None:
        slots = self.env["planning.slot"].sudo()
        start_of_today = fields.Datetime.to_datetime(
            f"{fields.Date.context_today(self)} 00:00:00"
        )
        for partner in self:
            partner_ids = (partner | partner.child_ids).ids
            base_domain = [("sale_line_id.order_id.partner_id", "in", partner_ids)]
            upcoming = slots.search(
                base_domain + [("start_datetime", ">=", start_of_today)],
                order="start_datetime asc, id asc",
                limit=1,
            )
            if upcoming:
                partner.scheduled_datetime = upcoming.start_datetime
                continue
            past = slots.search(
                base_domain + [("start_datetime", "<", start_of_today)],
                order="start_datetime desc, id desc",
                limit=1,
            )
            partner.scheduled_datetime = past.start_datetime if past else False

    def action_open_planning_slots(self) -> dict:
        """Open the customer's scheduled planning shifts (stat button)."""
        self.ensure_one()
        partners = self | self.child_ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Planning"),
            "res_model": "planning.slot",
            "view_mode": "gantt,calendar,list,form",
            "domain": [("sale_line_id.order_id.partner_id", "in", partners.ids)],
            "context": {
                "search_default_group_by_resource": 1,
                "planning_expand_resource": 1,
            },
            "target": "current",
        }