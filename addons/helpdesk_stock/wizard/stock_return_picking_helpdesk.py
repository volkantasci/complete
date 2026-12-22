# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class StockReturnPickingHelpdesk(models.TransientModel):
    _name = "stock.return.picking.helpdesk"
    _description = "Helpdesk Return Picking"

    ticket_id = fields.Many2one("helpdesk.ticket", string="Helpdesk Ticket")
    partner_id = fields.Many2one(related="ticket_id.partner_id", string="Customer")
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        compute="_compute_sale_order_id",  # clean-room bridge
        store=True,
        readonly=False,
    )
    picking_id = fields.Many2one(
        "stock.picking",
        string="Delivery to Return",
        compute="_compute_picking_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    suitable_picking_ids = fields.Many2many(
        "stock.picking",
        string="Suitable Deliveries",
        compute="_compute_suitable_picking_ids",
    )
    suitable_sale_order_ids = fields.Many2many(
        "sale.order",
        string="Suitable Sales Orders",
        compute="_compute_suitable_sale_orders",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids") or []
        active_id = self.env.context.get("active_id")
        ticket_ids = []
        if active_model == "helpdesk.ticket":
            if active_ids:
                ticket_ids = list(active_ids)
            elif active_id:
                ticket_ids = [active_id]
            if len(ticket_ids) > 1:
                raise UserError(
                    _("Returns can only be processed for one helpdesk ticket at a time.")
                )
        elif self.env.context.get("default_ticket_id"):
            ticket_ids = [self.env.context["default_ticket_id"]]
        if ticket_ids and "ticket_id" in fields_list:
            res["ticket_id"] = ticket_ids[0]
        return res

    def _get_suitable_picking_domain(self):
        self.ensure_one()
        ticket = self.ticket_id
        if not ticket:
            return [("id", "=", 0)]
        domain = [
            ("company_id", "=", ticket.company_id.id),
            ("state", "=", "done"),
            ("picking_type_code", "!=", "incoming"),
            ("location_dest_id.usage", "=", "customer"),
        ]
        if ticket.commercial_partner_id:
            domain.append(("partner_id", "child_of", ticket.commercial_partner_id.id))
        if self.sale_order_id:
            domain.append(("sale_id", "=", self.sale_order_id.id))
        return domain

    @api.depends("ticket_id", "sale_order_id")
    def _compute_suitable_picking_ids(self):  # clean-room bridge
        for wizard in self:
            if not wizard.ticket_id:
                wizard.suitable_picking_ids = self.env["stock.picking"]
                continue
            wizard.suitable_picking_ids = self.env["stock.picking"].search(
                wizard._get_suitable_picking_domain(),
                order="date_done desc, id desc",
            )

    @api.depends("ticket_id")
    def _compute_suitable_sale_orders(self):  # clean-room bridge
        for wizard in self:
            ticket = wizard.ticket_id
            if not ticket:
                wizard.suitable_sale_order_ids = self.env["sale.order"]
                continue
            domain = [
                ("company_id", "=", ticket.company_id.id),
                ("state", "=", "sale"),
                ("picking_ids.state", "=", "done"),
                ("picking_ids.picking_type_code", "!=", "incoming"),
                ("order_line.product_id.type", "!=", "service"),
            ]
            if ticket.commercial_partner_id:
                domain.append(
                    ("partner_id", "child_of", ticket.commercial_partner_id.id)
                )
            wizard.suitable_sale_order_ids = self.env["sale.order"].search(
                domain, order="date_order desc, id desc"
            )

    @api.depends("ticket_id", "suitable_sale_order_ids")
    def _compute_sale_order_id(self):
        for wizard in self:
            if wizard.sale_order_id and wizard.sale_order_id in wizard.suitable_sale_order_ids:
                continue
            wizard.sale_order_id = wizard.suitable_sale_order_ids[:1]

    @api.depends("ticket_id", "sale_order_id", "suitable_picking_ids")
    def _compute_picking_id(self):  # clean-room bridge
        for wizard in self:
            pickings = wizard.suitable_picking_ids
            if wizard.sale_order_id:
                order_pickings = pickings.filtered(
                    lambda picking, order=wizard.sale_order_id: picking.sale_id == order
                )
                if order_pickings:
                    pickings = order_pickings
            if wizard.picking_id and wizard.picking_id in pickings:
                continue
            wizard.picking_id = pickings[:1]

    def action_return_picking(self):  # clean-room bridge
        self.ensure_one()
        ticket = self.ticket_id
        if self.picking_id:
            new_picking = self.picking_id._create_return()  # clean-room bridge
        else:
            new_picking = self.env["stock.picking"]._create_empty_picking(ticket=ticket)
        new_picking.sudo().write({"ticket_id": ticket.id})
        ticket.sudo().write({"picking_ids": [Command.link(new_picking.id)]})
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_form")
        action.update(
            {
                "res_id": new_picking.id,
                "view_mode": "form",
                "views": [(False, "form")],
                "domain": [],
                "context": {},
            }
        )
        return action
