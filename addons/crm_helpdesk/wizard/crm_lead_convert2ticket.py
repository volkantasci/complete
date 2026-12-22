# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class CrmLeadConvert2Ticket(models.TransientModel):
    _name = "crm.lead.convert2ticket"
    _description = "Convert CRM Lead to Helpdesk Ticket"

    lead_id = fields.Many2one(
        "crm.lead",
        string="Lead",
        required=True,
        domain="[('type', '=', 'lead')]",
        default=lambda self: self.env.context.get("active_id"),
    )
    partner_id = fields.Many2one("res.partner", string="Customer")
    team_id = fields.Many2one("helpdesk.team", string="Assign to", required=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        lead = self.env["crm.lead"]
        lead_id = res.get("lead_id")
        if not lead_id and self.env.context.get("active_model") == "crm.lead":
            lead_id = self.env.context.get("active_id")
            if lead_id and "lead_id" in fields_list:
                res["lead_id"] = lead_id
        if lead_id:
            lead = lead.sudo().browse(lead_id)
        if lead:
            if "partner_id" in fields_list and not res.get("partner_id"):
                partner = lead._find_matching_partner()
                if partner:
                    res["partner_id"] = partner.id
        if "team_id" in fields_list and not res.get("team_id"):
            teams = self.env["helpdesk.team"].sudo().search([], limit=2)
            if len(teams) == 1:
                res["team_id"] = teams.id
        return res

    def action_lead_to_helpdesk_ticket(self) -> dict:
        self.ensure_one()
        lead = self.lead_id.sudo()
        partner = self.partner_id or lead.partner_id or lead._find_matching_partner()
        if not partner and (lead.contact_name or lead.partner_name):
            partner = lead._create_customer()
        vals = {
            "name": lead.name,
            'description': lead.description,
            "team_id": self.team_id.id,
            "partner_id": partner.id if partner else False,
            "partner_name": (partner.name if partner else False)
            or lead.partner_name
            or lead.contact_name
            or lead.name,
            "partner_email": (partner.email if partner else False) or lead.email_from or False,
            "partner_phone": (partner.phone if partner else False) or lead.phone or False,
            "campaign_id": lead.campaign_id.id or False,
            "medium_id": lead.medium_id.id or False,
            "source_id": lead.source_id.id or False,
        }
        ticket = (
            self.env["helpdesk.ticket"]
            .sudo()
            .with_context(mail_create_nosubscribe=True, helpdesk_partner_sync=False)
            .create(vals)
        )
        ticket.message_post_with_source(
            "mail.message_origin_link",
            render_values={"self": ticket, "origin": lead},
            subtype_xmlid="helpdesk.mt_ticket_new",
        )
        lead.sudo().message_change_thread(ticket)
        attachments = self.env["ir.attachment"].sudo().search(
            [("res_model", "=", "crm.lead"), ("res_id", "=", lead.id)]
        )
        if attachments:
            attachments.write({"res_model": "helpdesk.ticket", "res_id": ticket.id})
        lead.sudo().message_post(
            body=Markup("<p>%s %s</p>")
            % (_("A helpdesk ticket was created from this lead:"), ticket._get_html_link())
        )
        lead.sudo().write({"active": False})
        try:
            self.env["helpdesk.ticket"].browse(ticket.id).check_access("read")
        except AccessError:
            action = self.env["ir.actions.act_window"]._for_xml_id("crm.crm_lead_all_leads")
            action.update({"res_id": lead.id, "view_mode": "form", "views": [(False, "form")]})
            return action
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_tree"
        )
        action.update({"res_id": ticket.id, "view_mode": "form", "views": [(False, "form")]})
        return action
