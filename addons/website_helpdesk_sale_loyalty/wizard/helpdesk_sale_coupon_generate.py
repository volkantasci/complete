# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, models
from odoo.exceptions import ValidationError
from odoo.fields import Command


class HelpdeskSaleCouponGenerate(models.TransientModel):  # clean-room bridge
    _inherit = "helpdesk.sale.coupon.generate"  # clean-room bridge

    def action_coupon_generate_share(self):  # clean-room bridge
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
        return self.env["coupon.share"].sudo().create_share_action(coupon=card)
