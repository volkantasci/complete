# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.fields import Command


class StockPicking(models.Model):
    _inherit = "stock.picking"

    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Helpdesk Ticket",
        copy=False,
        index="btree_not_null",
    )
    ticket_visibility = fields.Selection(
        related="ticket_id.team_id.privacy_visibility",
        string="Ticket Visibility",
    )
    is_replacement = fields.Boolean(
        string="Replacement Delivery",
        default=False,
        copy=False,
    )

    def _get_helpdesk_html_link(self):
        if not self:
            return Markup("")
        picking = self[0]
        href = f"/odoo/action-stock.action_picking_tree_all/{picking.id}"
        return Markup('<a href="%s" data-oe-model="stock.picking" data-oe-id="%s">%s</a>') % (
            href,
            picking.id,
            picking.display_name,
        )

    @api.model_create_multi
    def create(self, vals_list):
        pickings = super().create(vals_list)
        if self.env.context.get("replacement_create_trigger"):
            for picking in pickings.filtered("ticket_id"):
                ticket = picking.ticket_id.sudo()
                if not picking.is_replacement:
                    picking.sudo().write({"is_replacement": True})
                ticket.write({"picking_ids": [Command.link(picking.id)]})
                ticket.message_post_with_source(
                    "helpdesk_stock.replacement_creation_ticket",
                    subtype_xmlid="mail.mt_note",
                )
                picking.message_post_with_source(
                    "helpdesk_stock.replacement_creation_picking",
                    subtype_xmlid="mail.mt_note",
                )
        return pickings

    def _compute_state(self):
        old_states = {picking.id: picking.state for picking in self if picking.id}
        super()._compute_state()
        for picking in self:
            old_state = old_states.get(picking.id)
            if (
                picking.state in ("done", "cancel")
                and old_state != picking.state
                and picking.ticket_id
            ):
                picking._notify_ticket_state_change()

    def _notify_ticket_state_change(self):
        for picking in self:
            ticket = picking.ticket_id
            if not ticket:
                continue
            if picking.is_replacement:
                if not ticket.use_product_replacements:
                    continue
                subtype = "helpdesk.mt_ticket_delivery_status"
                description = _("Replacement delivery status updated")
            else:
                if not ticket.use_product_returns:
                    continue
                subtype = "helpdesk.mt_ticket_return_status"
                description = _("Return transfer status updated")
            state_label = dict(picking._fields["state"].selection).get(
                picking.state, picking.state
            )
            ticket.sudo().message_post(
                body=Markup("<p>%s: %s %s</p>")
                % (description, state_label, picking._get_helpdesk_html_link()),
                subtype_xmlid=subtype,
            )

    def _create_empty_picking(self, ticket=None):
        ticket = ticket or self.ticket_id
        if not ticket:
            ticket_id = self.env.context.get("default_ticket_id")
            if ticket_id:
                ticket = self.env["helpdesk.ticket"].browse(ticket_id)
        if not ticket:
            return self.env["stock.picking"]
        ticket.ensure_one()
        Pickings = self.env["stock.picking"].with_company(ticket.company_id)
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", ticket.company_id.id)], limit=1
        )
        return_type = self.env["stock.picking.type"]
        if warehouse:
            return_type = (
                warehouse.out_type_id.return_picking_type_id
                or warehouse.in_type_id
                or warehouse.out_type_id
            )
        if not return_type:
            return_type = self.env["stock.picking.type"].search(
                [("company_id", "=", ticket.company_id.id)], limit=1
            )
        vals = {
            "picking_type_id": return_type.id,
            "partner_id": ticket.partner_id.id,
            "origin": ticket.display_name,
            "ticket_id": ticket.id,
        }
        return Pickings.create(vals)

    def action_linked_ticket(self):  # clean-room bridge
        self.ensure_one()
        if not self.ticket_id:
            return False
        action = self.env["ir.actions.actions"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_my"
        )
        action.update(
            {
                "res_id": self.ticket_id.id,
                "view_mode": "form",
                "views": [(False, "form")],
                "domain": [],
                "context": {},
            }
        )
        return action
