# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models


class HelpdeskTicketCrm(models.Model):
    _inherit = "helpdesk.ticket"

    def _find_matching_partner(self, force_create: bool = False):
        self.ensure_one()
        partner = self.partner_id
        if (not partner) and self.partner_email:
            partner = self._partner_find_from_emails_single([self.partner_email], no_create=True)
        if (not partner) and self.partner_phone:
            partner = self.env["res.partner"].search(
                [("phone_mobile_search", "=", self.partner_phone)], limit=1
            )
        if not partner and force_create and (self.partner_name or self.name):
            partner = self.env["res.partner"].sudo().create(
                {
                    "name": self.partner_name or self.name,
                    "email": self.partner_email or False,
                    "phone": self.partner_phone or False,
                    "company_id": self.company_id.id if self.company_id else False,
                }
            )
        return partner

    def action_convert_to_lead(self) -> dict:
        self.ensure_one()
        leads_enabled = self.env.user.has_group("crm.group_use_lead")
        team = self.env["crm.team"]._get_default_team_id(user_id=self.user_id.id)
        view = self.env.ref("crm_helpdesk.helpdesk_ticket_to_lead_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": _("Convert to Lead") if leads_enabled else _("Convert to Opportunity"),
            "res_model": "helpdesk.ticket.to.lead",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {
                "default_ticket_id": self.id,
                "default_team_id": team.id,
                "default_convert_to": "lead" if leads_enabled else "opportunity",
                "dialog_size": "medium",
            },
        }
