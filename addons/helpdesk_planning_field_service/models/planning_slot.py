# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import _, fields, models
from odoo.exceptions import AccessError


class PlanningSlotHelpdesk(models.Model):
    _inherit = "planning.slot"

    def _default_name(self):
        ticket_id = self.env.context.get("default_helpdesk_ticket_id")
        if not ticket_id:
            return False
        ticket = self.env["helpdesk.ticket"].browse(ticket_id).exists()
        if not ticket:
            return False
        try:
            ticket.check_access("read")
        except AccessError:
            return False
        return ticket.name

    name = fields.Text(string="Note", default=_default_name)
    helpdesk_ticket_id = (
        fields.Many2one(
            "helpdesk.ticket",
            string="Helpdesk Ticket",
            index="btree_not_null",
            readonly=True,
            copy=False,
        )
    )

    def action_open_helpdesk_ticket(self) -> dict | bool:
        self.ensure_one()
        if not self.helpdesk_ticket_id:
            return False
        action = self.env["ir.actions.actions"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_my"
        )
        action.update(
            {
                "res_id": self.helpdesk_ticket_id.id,
                "view_mode": "form",
                "views": [(False, "form")],
                "context": {"create": False},
            }
        )
        return action

    def write(self, vals):
        old_states = (
            {slot.id: slot.state for slot in self} if "state" in vals else {}
        )
        res = super().write(vals)
        if vals.get("state") == "4_completed":
            for slot in self:
                if old_states.get(slot.id) == "4_completed":
                    continue
                ticket = slot.helpdesk_ticket_id
                if not ticket or not ticket.use_fsm:
                    continue
                ticket.sudo().message_post(
                    body=Markup("<p>%s %s</p>")
                    % (
                        _("Onsite intervention completed:"),
                        slot._get_html_link(),
                    ),
                    subtype_xmlid="helpdesk_planning_field_service.mt_ticket_intervention_completed",
                )
        return res
