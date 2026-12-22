# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command


class HelpdeskSaleCouponGenerate(models.TransientModel):  # clean-room bridge
    _name = "helpdesk.sale.coupon.generate"
    _description = "Generate a Coupon"

    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Helpdesk Ticket",
        required=True,
    )
    company_id = fields.Many2one(
        related="ticket_id.company_id",
        string="Company",
    )
    program = fields.Many2one(
        "loyalty.program",
        string="Coupon Program",
        required=True,
        check_company=True,
        domain="[('program_type', '=', 'coupons'), ('applies_on', 'in', ['current', 'both']), "
        "('trigger', '=', 'with_code'), '|', ('company_id', '=', company_id), "
        "('company_id', '=', False)]",
    )
    points_granted = fields.Float(
        string="Points Granted",
        default=1.0,
    )
    points_name = fields.Char(
        related="program.portal_point_name",
        string="Points Name",
    )
    valid_until = fields.Date(string="Valid Until")

    def _get_default_program(self, ticket=None):
        ticket = ticket or (self[:1].ticket_id if self else self.env["helpdesk.ticket"])
        company = ticket.company_id or self.env.company
        return self.env["loyalty.program"].search(
            [
                ("program_type", "=", "coupons"),
                ("applies_on", "in", ["current", "both"]),
                ("trigger", "=", "with_code"),
                ("active", "=", True),
                "|",
                ("company_id", "=", company.id),
                ("company_id", "=", False),
            ],
            limit=1,
        )

    def _get_default_template(self):
        self.ensure_one()
        program = self.program
        if program:
            template = program.communication_plan_ids.filtered(
                lambda plan: plan.trigger == "create"
            ).mail_template_id[:1]
            if template:
                return template
            if program.mail_template_id:
                return program.mail_template_id
        return self.env.ref(
            "loyalty.mail_template_loyalty_card", raise_if_not_found=False
        )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ticket_id = res.get("ticket_id") or self.env.context.get("default_ticket_id")
        if not ticket_id and self.env.context.get("active_model") == "helpdesk.ticket":
            active_id = self.env.context.get("active_id")
            active_ids = self.env.context.get("active_ids") or []
            ticket_id = active_id or (active_ids[0] if active_ids else False)
        if ticket_id:
            res["ticket_id"] = ticket_id
            if "program" in fields_list and not res.get("program"):
                program = self._get_default_program(
                    self.env["helpdesk.ticket"].browse(ticket_id)
                )
                if program:
                    res["program"] = program.id
        return res

    def action_coupon_generate_send(self):  # clean-room bridge
        self.ensure_one()
        ticket = self.ticket_id
        if not ticket:
            raise ValidationError(_("A helpdesk ticket is required to generate a coupon."))
        if not self.program:
            raise ValidationError(_("Please select a coupon program."))
        card = (
            self.env["loyalty.card"]
            .sudo()
            .with_company(ticket.company_id)
            .with_context(action_no_send_mail=True, loyalty_no_mail=True)
            .create(
                {
                    "program_id": self.program.id,
                    "partner_id": ticket.partner_id.id,
                    "expiration_date": self.valid_until or False,
                }
            )
        )
        if self.points_granted:
            card._adjust_points(
                self.points_granted,
                description=_("Coupon for ticket %s") % ticket.display_name,
                order_model="helpdesk.ticket",
                order_id=ticket.id,
            )
        ticket.sudo().write({"coupon_ids": [Command.link(card.id)]})
        ticket.sudo().message_post(
            body=Markup("<p>%s %s</p>")
            % (_("A coupon was generated for this ticket:"), card._get_helpdesk_html_link()),
            subtype_xmlid="mail.mt_note",
        )
        card.sudo().message_post(
            body=Markup("<p>%s %s</p>")
            % (_("Linked helpdesk ticket:"), ticket._get_html_link()),
            subtype_xmlid="mail.mt_note",
        )
        compose_form = self.env.ref(
            "mail.email_compose_message_wizard_form", raise_if_not_found=False
        )
        template = self._get_default_template()
        context = {
            "default_model": "loyalty.card",
            "default_res_ids": card.ids,
            "default_template_id": template.id if template else False,
            "default_composition_mode": "comment",
            "from_helpdesk_ticket": ticket.id,
        }
        action = {
            "name": _("Compose Email"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "mail.compose.message",
            "target": "new",
            "context": context,
        }
        if compose_form:
            action.update(
                {
                    "views": [(compose_form.id, "form")],
                    "view_id": compose_form.id,
                }
            )
        return action
