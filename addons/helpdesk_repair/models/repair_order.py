# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models


class RepairOrder(models.Model):
    _inherit = "repair.order"

    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Helpdesk Ticket",
        index="btree_not_null",
        copy=False,
    )
    description = fields.Char(string="Description")

    def _get_helpdesk_html_link(self):
        self.ensure_one()
        href = f"/odoo/action-helpdesk_repair.action_repair_order_form/{self.id}"
        return Markup('<a href="%s" data-oe-model="repair.order" data-oe-id="%s">%s</a>') % (
            href,
            self.id,
            self.display_name,
        )

    @api.model_create_multi
    def create(self, vals_list):
        repairs = super().create(vals_list)
        for repair in repairs.filtered("ticket_id"):
            ticket = repair.ticket_id.sudo()
            repair.message_post(
                body=Markup("<p>%s %s</p>")
                % (_("Related helpdesk ticket:"), ticket._get_html_link()),
                subtype_xmlid="mail.mt_note",
            )
            ticket.message_post(
                body=Markup("<p>%s %s</p>")
                % (_("Related repair order:"), repair._get_helpdesk_html_link()),
                subtype_xmlid="mail.mt_note",
            )
        return repairs

    def write(self, vals):
        previous_states = {repair.id: repair.state for repair in self}
        res = super().write(vals)
        if "state" in vals:
            for repair in self:
                old_state = previous_states.get(repair.id)
                if (
                    repair.ticket_id
                    and repair.state in ("done", "cancel")
                    and old_state != repair.state
                    and repair.ticket_id.use_product_repairs
                ):
                    state_label = dict(repair._fields["state"].selection).get(
                        repair.state, repair.state
                    )
                    repair.ticket_id.sudo().message_post(
                        body=Markup("<p>%s: %s %s</p>")
                        % (
                            _("Repair order status updated"),
                            state_label,
                            repair._get_helpdesk_html_link(),
                        ),
                        subtype_xmlid="helpdesk.mt_ticket_repair_status",
                    )
        return res

    def action_create_sale_order(self):
        records = self
        default_user_id = self.env.context.get("default_user_id")
        if default_user_id:
            user = self.env["res.users"].sudo().browse(default_user_id).exists()
            if not user or not user.has_group("sales_team.group_sale_salesman"):
                context = dict(self.env.context)
                context["default_user_id"] = False
                records = self.with_context(**context)
        return super(RepairOrder, records).action_create_sale_order()
