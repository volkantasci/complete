# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models


class HelpdeskTicket(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket"

    coupon_ids = fields.Many2many(
        "loyalty.card",
        string="Coupons and Gift Cards",
        copy=False,
    )
    coupons_count = fields.Integer(
        string="Coupons Count",
        compute="_compute_coupon_counts",
    )
    gift_card_count = fields.Integer(
        string="Gift Cards Count",
        compute="_compute_coupon_counts",
    )

    def _default_giftcard_program_id(self):
        company = self.company_id or self.env.company
        return self.env["loyalty.program"].search(
            [
                ("program_type", "=", "gift_card"),
                ("active", "=", True),
                "|",
                ("company_id", "=", company.id),
                ("company_id", "=", False),
            ],
            limit=1,
        )

    default_giftcard_program_id = fields.Many2one(  # clean-room bridge
        "loyalty.program",
        string="Default Gift Card Program",
        domain="[('program_type', '=', 'gift_card')]",
        default=_default_giftcard_program_id,
    )

    @api.depends("coupon_ids", "coupon_ids.program_type")
    def _compute_coupon_counts(self):
        for ticket in self:
            ticket.coupons_count = len(
                ticket.coupon_ids.filtered(
                    lambda card: card.program_type == "coupons"
                )
            )
            ticket.gift_card_count = len(
                ticket.coupon_ids.filtered(
                    lambda card: card.program_type == "gift_card"
                )
            )

    def open_coupons(self):
        self.ensure_one()
        program_type = self.env.context.get("program_type")
        cards = self.coupon_ids.filtered(
            lambda card: not program_type or card.program_type == program_type
        )
        action = self.env["ir.actions.actions"]._for_xml_id(
            "helpdesk_sale_loyalty.loyalty_open_card_action"
        )
        action.update(
            {
                "domain": [("id", "in", cards.ids)],
                "context": {"create": False},
            }
        )
        if len(cards) == 1:
            action.update(
                {
                    "res_id": cards.id,
                    "views": [(False, "form")],
                    "view_mode": "form",
                }
            )
        else:
            action.update(
                {
                    "res_id": False,
                    "views": [(False, "list"), (False, "form")],
                    "view_mode": "list,form",
                }
            )
            if not cards:
                action["help"] = Markup(
                    '<p class="o_view_nocontent_smiling_face">%s</p>'
                ) % _("No coupons or gift cards have been generated for this ticket yet.")
        return action
