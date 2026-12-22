# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command


class LoyaltyGenerateWizard(models.TransientModel):
    _inherit = "loyalty.generate.wizard"

    program_id = fields.Many2one(
        "loyalty.program",
        required=False,
        default=lambda self: (
            self.env.context.get("active_id", False)
            if self.env.context.get("active_model") == "loyalty.program"
            else False
        )
        or self.env.context.get("default_program_id", False),
    )
    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Helpdesk Ticket",
    )
    company_id = fields.Many2one(
        related="ticket_id.company_id",
        string="Company",
    )
    valid_until_in_past = fields.Boolean(
        string="Valid Until In Past",
        compute="_compute_valid_until_in_past",
    )

    @api.depends("valid_until")
    def _compute_valid_until_in_past(self):
        today = fields.Date.context_today(self)
        for wizard in self:
            wizard.valid_until_in_past = bool(
                wizard.valid_until and wizard.valid_until < today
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
            ticket = self.env["helpdesk.ticket"].browse(ticket_id)
            res["ticket_id"] = ticket.id
            if "program_id" in fields_list and not res.get("program_id"):
                program = ticket.default_giftcard_program_id
                if not program:
                    company = ticket.company_id or self.env.company
                    program = self.env["loyalty.program"].search(
                        [
                            ("program_type", "=", "gift_card"),
                            ("active", "=", True),
                            "|",
                            ("company_id", "=", company.id),
                            ("company_id", "=", False),
                        ],
                        limit=1,
                    )
                if program:
                    res["program_id"] = program.id
        return res

    def _copy_card_messages_to_ticket(self, card, ticket):
        messages = card.sudo().message_ids.filtered(
            lambda message: message.message_type in ("comment", "email")
            and not (message.subtype_id and message.subtype_id.internal)
        )
        for message in messages.sorted("id"):
            ticket.sudo().message_post(
                body=message.body,
                attachment_ids=message.attachment_ids.ids,
                subtype_xmlid="mail.mt_comment",
            )
        mails = self.env["mail.mail"].sudo().search(
            [("model", "=", "loyalty.card"), ("res_id", "=", card.id)]
        )
        for mail in mails:
            ticket.sudo().message_post(
                body=mail.body_html,
                attachment_ids=mail.attachment_ids.ids,
                subtype_xmlid="mail.mt_comment",
            )

    def generate_giftcard(self):
        self.ensure_one()
        if not self.program_id:
            raise ValidationError(_("Please select a loyalty program."))
        ticket = self.ticket_id
        if not ticket:
            raise ValidationError(_("A helpdesk ticket is required to generate a gift card."))
        self.write(
            {
                "mode": "selected",
                "coupon_qty": 1,
                "customer_ids": [Command.set(ticket.partner_id.ids)],
            }
        )
        coupons = self.sudo().with_company(ticket.company_id).generate_coupons()
        coupon = coupons[:1]
        if coupon:
            ticket.sudo().write({"coupon_ids": [Command.link(coupon.id)]})
            self._copy_card_messages_to_ticket(coupon, ticket)
            ticket.sudo().message_post(
                body=Markup("<p>%s %s</p>")
                % (
                    _("A gift card was generated for this ticket:"),
                    coupon._get_helpdesk_html_link(),
                ),
                subtype_xmlid="mail.mt_note",
            )
            coupon.sudo().message_post_with_source(
                "mail.message_origin_link",
                render_values={"self": coupon, "origin": ticket},
                subtype_xmlid="mail.mt_note",
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Gift Card"),
                "message": _("The gift card has been generated and sent to the customer."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
