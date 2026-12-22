# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class HelpdeskTicket(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket"

    has_partner_picking = fields.Boolean(
        string="Has Customer Transfers",
        compute="_compute_has_partner_picking",
        groups="stock.group_stock_user",  # clean-room bridge
    )
    picking_ids = fields.Many2many(
        "stock.picking",
        string="Transfers",
        copy=False,
    )
    replacement_count = fields.Integer(
        string="Replacement Count",
        compute="_compute_picking_counts",
    )
    pickings_count = fields.Integer(
        string="Return Count",
        compute="_compute_picking_counts",
    )

    @api.depends("commercial_partner_id", "company_id")
    def _compute_has_partner_picking(self):  # clean-room bridge
        for ticket in self:
            partner = ticket.commercial_partner_id
            if not partner:
                ticket.has_partner_picking = False
                continue
            has_sale_line = bool(
                self.env["sale.order.line"]
                .sudo()
                .search_count(
                    [
                        ("order_id.state", "=", "sale"),
                        ("order_id.company_id", "=", ticket.company_id.id),
                        ("order_id.partner_id", "child_of", partner.id),
                        ("product_id.type", "!=", "service"),
                    ],
                    limit=1,
                )
            )
            has_move = bool(
                self.env["stock.move"]
                .sudo()
                .search_count(
                    [
                        ("state", "=", "done"),
                        ("company_id", "=", ticket.company_id.id),
                        ("location_dest_id.usage", "=", "customer"),
                        ("picking_id.partner_id", "child_of", partner.id),
                        ("picking_id.is_replacement", "=", False),
                    ],
                    limit=1,
                )
            )
            ticket.has_partner_picking = has_sale_line or has_move

    @api.depends("picking_ids", "picking_ids.is_replacement")
    def _compute_picking_counts(self):
        for ticket in self:
            replacements = ticket.picking_ids.filtered("is_replacement")
            ticket.replacement_count = len(replacements)
            ticket.pickings_count = len(ticket.picking_ids) - len(replacements)

    @api.depends(
        "partner_id",
        "use_credit_notes",
        "use_product_returns",
        "use_product_repairs",
    )
    def _calc_display_extra_info(self):
        super()._calc_display_extra_info()
        for ticket in self:
            if (ticket.partner_id or ticket.use_product_repairs) and (
                ticket.use_credit_notes
                or ticket.use_product_returns
                or ticket.use_product_repairs
            ):
                ticket.display_extra_info = True

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if not self.env.user.has_group("stock.group_stock_user"):
            for vals in vals_list:
                vals.pop("product_id", None)
        return vals_list

    def action_view_pickings(self):
        self.ensure_one()
        pickings = self.picking_ids.filtered(lambda picking: not picking.is_replacement)
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")
        action.update(
            {
                "name": "Returns",
                "domain": [("id", "in", pickings.ids)],
                "context": {"create": False},
            }
        )
        if len(pickings) == 1:
            action.update(
                {
                    "res_id": pickings.id,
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
        return action

    def _get_action_replacements_context(self):  # clean-room bridge
        self.ensure_one()
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )
        picking_type = warehouse.out_type_id if warehouse else self.env["stock.picking.type"]
        if not picking_type:
            picking_type = self.env["stock.picking.type"].search(
                [
                    ("company_id", "=", self.company_id.id),  # clean-room bridge
                    ("code", "=", "outgoing"),
                ],
                limit=1,
            )
        return {
            "default_picking_type_id": picking_type.id,
            "default_partner_id": self.partner_id.id,
            "default_origin": self.display_name,
            "default_ticket_id": self.id,
            "default_is_replacement": True,
            "replacement_create_trigger": True,
        }

    def action_view_replacements(self):  # clean-room bridge
        self.ensure_one()
        pickings = self.picking_ids.filtered("is_replacement")
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")
        action.update(
            {
                "name": "Deliveries",
                "domain": [("id", "in", pickings.ids)],
                "context": {"create": False},
            }
        )
        if len(pickings) == 1:
            action.update(
                {
                    "res_id": pickings.id,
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
        return action

    def action_create_replacement(self):  # clean-room bridge
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_form")
        action.update(
            {
                "name": "Replacement Delivery",
                "context": self._get_action_replacements_context(),
            }
        )
        return action
