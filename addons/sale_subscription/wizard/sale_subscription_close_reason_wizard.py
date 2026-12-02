# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class SaleSubscriptionCloseReasonWizard(models.TransientModel):
    _name = "sale.subscription.close.reason.wizard"
    _description = "Close Subscription Wizard"

    order_id = fields.Many2one(
        comodel_name="sale.order",
        string="Subscription",
        required=True,
    )
    close_date = fields.Date(
        string="Close Date",
        required=True,
        default=fields.Date.context_today,
    )
    close_reason_id = fields.Many2one(
        comodel_name="sale.order.close.reason",
        string="Close Reason",
        required=True,
    )

    def set_close(self):
        self.ensure_one()
        self.order_id.set_close(
            close_reason_id=self.close_reason_id.id,
            close_date=self.close_date,
        )
        return {"type": "ir.actions.act_window_close"}
