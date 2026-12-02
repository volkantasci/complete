# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class SaleSubscriptionChangeCustomerWizard(models.TransientModel):
    _name = "sale.subscription.change.customer.wizard"
    _description = "Change Subscription Customer Wizard"

    order_id = fields.Many2one(
        comodel_name="sale.order",
        string="Subscription",
        required=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="New Customer",
        required=True,
    )
    partner_invoice_id = fields.Many2one(
        comodel_name="res.partner",
        string="Invoice Address",
        required=True,
    )
    partner_shipping_id = fields.Many2one(
        comodel_name="res.partner",
        string="Delivery Address",
        required=True,
    )

    @api.onchange("partner_id")
    def _onchange_partner_addresses(self):
        if self.partner_id:
            addr = self.partner_id.address_get(["invoice", "delivery"])
            self.partner_invoice_id = addr.get("invoice") or self.partner_id.id
            self.partner_shipping_id = addr.get("delivery") or self.partner_id.id

    def close(self):
        self.ensure_one()
        self.order_id.write(
            {
                "partner_id": self.partner_id.id,
                "partner_invoice_id": self.partner_invoice_id.id,
                "partner_shipping_id": self.partner_shipping_id.id,
            }
        )
        return {"type": "ir.actions.act_window_close"}
