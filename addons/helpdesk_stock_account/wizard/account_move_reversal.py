# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    product_id = fields.Many2one(
        "product.product",
        string="Product",
        check_company=True,
        domain="[('id', 'in', suitable_product_ids)]",
    )
    lot_id = fields.Many2one(
        "stock.lot",
        string="Lot/Serial Number",
        check_company=True,
        domain="[('product_id', '=', product_id)]",  # clean-room bridge
    )
    tracking = fields.Selection(
        related="product_id.tracking",
        string="Product Tracking",
    )
    suitable_product_ids = fields.Many2many(  # clean-room bridge
        "product.product",
        string="Suitable Products",
        compute="_compute_suitable_product_ids",
        groups="stock.group_stock_user",  # clean-room bridge
    )

    def _get_suitable_so_domain(self):  # clean-room bridge
        domain = super()._get_suitable_so_domain()  # clean-room bridge
        if self.product_id:
            domain.append(("order_line.product_id", "=", self.product_id.id))
        return domain

    def _get_suitable_move_domain(self):  # clean-room bridge
        domain = super()._get_suitable_move_domain()  # clean-room bridge
        if self.product_id:
            domain.append(("invoice_line_ids.product_id", "=", self.product_id.id))
        return domain

    def _get_default_so_domain(self):
        domain = super()._get_default_so_domain()
        if self.product_id:
            domain.append(("order_line.product_id", "=", self.product_id.id))
        return domain

    def _get_default_moves_domain(self):
        domain = super()._get_default_moves_domain()
        if self.product_id:
            domain.append(("invoice_line_ids.product_id", "=", self.product_id.id))
        return domain

    @api.depends("helpdesk_ticket_id", "company_id")
    def _compute_suitable_product_ids(self):  # clean-room bridge
        for wizard in self:
            ticket = wizard.helpdesk_ticket_id
            partner = ticket.commercial_partner_id if ticket else False
            if not ticket or not partner:
                wizard.suitable_product_ids = self.env["product.product"]
                continue
            company = ticket.company_id
            sale_lines = self.env["sale.order.line"].sudo().search(
                [
                    ("order_id.state", "=", "sale"),
                    ("order_id.company_id", "=", company.id),
                    ("order_id.partner_id", "child_of", partner.id),
                    ("product_id", "!=", False),
                ]
            )
            move_lines = self.env["stock.move.line"].sudo().search(
                [
                    ("state", "=", "done"),
                    ("company_id", "=", company.id),
                    ("location_dest_id.usage", "=", "customer"),
                    ("picking_id.partner_id", "child_of", partner.id),
                    ("product_id", "!=", False),
                ]
            )
            products = (sale_lines.product_id | move_lines.product_id).filtered(
                lambda product: product.sale_ok
            )
            wizard.suitable_product_ids = products

    @api.depends(
        "helpdesk_ticket_id",
        "helpdesk_sale_order_id",
        "company_id",
        "product_id",
    )
    def _compute_suitable_moves(self):  # clean-room bridge
        super()._compute_suitable_moves()  # clean-room bridge
        for wizard in self:
            if wizard.product_id:
                product = wizard.product_id
                wizard.suitable_move_ids = wizard.suitable_move_ids.filtered(
                    lambda move, product=product: product
                    in (getattr(move, "_origin", False) or move).invoice_line_ids.product_id
                )

    @api.depends(
        "helpdesk_ticket_id",
        "helpdesk_sale_order_id",
        "company_id",
        "product_id",
    )
    def _compute_suitable_sale_orders(self):  # clean-room bridge
        super()._compute_suitable_sale_orders()  # clean-room bridge
        for wizard in self:
            if wizard.product_id:
                product = wizard.product_id
                wizard.suitable_sale_order_ids = wizard.suitable_sale_order_ids.filtered(
                    lambda order, product=product: product
                    in (getattr(order, "_origin", False) or order).order_line.product_id
                )

    def reverse_moves(self, is_modify=False):
        self.ensure_one()
        action = super().reverse_moves(is_modify=is_modify)
        if not self.move_ids or not self.new_move_ids or not self.product_id:
            return action
        for move in self.new_move_ids:
            unwanted_lines = move.invoice_line_ids.filtered(
                lambda line: line.product_id != self.product_id
            )
            if unwanted_lines:
                unwanted_lines.unlink()
            if self.product_id.type == "consu":
                for line in move.invoice_line_ids.filtered(
                    lambda account_line: account_line.product_id == self.product_id
                ):
                    delivered_quantity = sum(line.sale_line_ids.mapped("qty_delivered"))
                    if delivered_quantity:
                        line.quantity = max(line.quantity - delivered_quantity, 0.0)
        return action
