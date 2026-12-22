# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HelpdeskTicketToLeadWizard(models.TransientModel):
    _name = "helpdesk.ticket.to.lead"
    _description = "Convert Helpdesk Ticket to Lead or Opportunity"

    convert_to = fields.Selection(
        [("opportunity", "Opportunity"), ("lead", "Lead")],
        string="Convert To",
        required=True,
        default=lambda self: "lead"
        if self.env.user.has_group("crm.group_use_lead")
        else "opportunity",
    )
    force_assignment = fields.Boolean(string="Force Assignment", default=True)
    ticket_id = fields.Many2one("helpdesk.ticket", string="Ticket", required=True)
    action = fields.Selection(
        [
            ("create", "Create a new customer"),
            ("exist", "Link to an existing customer"),
            ("nothing", "Do not link a customer"),
        ],
        string="Customer Action",
        compute="_compute_action",
        store=True,
        readonly=False,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        compute="_compute_partner_id",
        store=True,
        readonly=False,
    )
    team_id = fields.Many2one(
        "crm.team",
        string="Sales Team",
        compute="_compute_team_id",
        store=True,
        readonly=False,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Salesperson",
        compute="_compute_user_id",
        store=True,
        readonly=False,
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ticket_id = res.get("ticket_id")
        if not ticket_id and self.env.context.get("active_model") == "helpdesk.ticket":
            ticket_id = self.env.context.get("active_id")
            if ticket_id and "ticket_id" in fields_list:
                res["ticket_id"] = ticket_id
        if ticket_id:
            ticket = self.env["helpdesk.ticket"].browse(ticket_id)
            if not ticket.active:
                raise ValidationError(
                    _("An archived ticket cannot be converted into a lead or opportunity.")
                )
        return res

    @api.depends("ticket_id")
    def _compute_action(self):
        for wizard in self:
            ticket = wizard.ticket_id
            if not ticket:
                wizard.action = "nothing"
            elif ticket._find_matching_partner():
                wizard.action = "exist"
            elif ticket.partner_name or ticket.partner_email or ticket.partner_phone:
                wizard.action = "create"
            else:
                wizard.action = "nothing"

    @api.depends("ticket_id")
    def _compute_partner_id(self):
        for wizard in self:
            ticket = wizard.ticket_id
            wizard.partner_id = ticket._find_matching_partner() if ticket else False

    @api.depends("ticket_id", "convert_to")
    def _compute_team_id(self):
        for wizard in self:
            ticket = wizard.ticket_id
            domain = (
                [("use_leads", "=", True)]
                if wizard.convert_to == "lead"
                else [("use_opportunities", "=", True)]
            )
            wizard.team_id = self.env["crm.team"]._get_default_team_id(
                user_id=ticket.user_id.id if ticket and ticket.user_id else False,
                domain=domain,
            )

    @api.depends("ticket_id", "team_id")
    def _compute_user_id(self):
        for wizard in self:
            ticket = wizard.ticket_id
            if ticket and ticket.user_id:
                wizard.user_id = ticket.user_id
            elif wizard.team_id and wizard.team_id.user_id:
                wizard.user_id = wizard.team_id.user_id
            else:
                wizard.user_id = False

    def action_convert_to_lead(self) -> dict:
        self.ensure_one()
        ticket = self.ticket_id
        if not ticket.active:
            raise ValidationError(
                _("An archived ticket cannot be converted into a lead or opportunity.")
            )
        if self.action == "create":
            partner = ticket._find_matching_partner(force_create=True)
        elif self.action == "exist":
            partner = self.partner_id or ticket._find_matching_partner()
        else:
            partner = self.env["res.partner"]
        lead_type = self.convert_to or (
            "lead" if self.env.user.has_group("crm.group_use_lead") else "opportunity"
        )
        lead_vals = {
            "name": ticket.name,
            "description": ticket.description,
            "type": lead_type,
            "partner_id": partner.id if partner else False,
            "team_id": self.team_id.id or False,
            "email_from": ticket.partner_email or (partner.email if partner else False),
            "phone": ticket.partner_phone or (partner.phone if partner else False),
            "campaign_id": ticket.campaign_id.id or False,
            "medium_id": ticket.medium_id.id or False,
            "source_id": ticket.source_id.id or False,
        }
        if self.force_assignment:
            lead_vals["user_id"] = self.user_id.id or False
        if not partner:
            lead_vals["contact_name"] = ticket.partner_name or False
            lead_vals["partner_name"] = ticket.partner_name or False
        lead = self.env["crm.lead"].sudo().create(lead_vals)
        lead.message_post_with_source(
            "mail.message_origin_link",
            render_values={"self": lead, "origin": ticket},
            subtype_xmlid="mail.mt_note",
        )
        ticket.sudo().message_change_thread(lead.sudo())
        attachments = self.env["ir.attachment"].sudo().search(
            [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
        )
        if attachments:
            attachments.write({"res_model": "crm.lead", "res_id": lead.id})
        ticket.sudo().write({"active": False})
        ticket.sudo().message_post_with_source(
            "helpdesk.ticket_conversion_link",
            subtype_xmlid="mail.mt_note",
        )
        try:
            self.env["crm.lead"].browse(lead.id).check_access("read")
        except AccessError:
            action = self.env["ir.actions.act_window"]._for_xml_id(
                "helpdesk.helpdesk_ticket_action_main_tree"
            )
            action.update({"res_id": ticket.id, "view_mode": "form", "views": [(False, "form")]})
            return action
        action = self.env["ir.actions.act_window"]._for_xml_id("crm.crm_lead_all_leads")
        action.update({"res_id": lead.id, "view_mode": "form", "views": [(False, "form")]})
        action["context"] = {"show_create_ticket": False}
        return action
