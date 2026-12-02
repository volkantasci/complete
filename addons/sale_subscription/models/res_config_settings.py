# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    subscription_consolidate_invoices = fields.Boolean(
        string="Consolidate Recurring Invoices",
        config_parameter="sale_subscription.consolidate_invoices",
        default=False,
        help="Group due subscriptions for the same customer onto a single invoice when possible.",
    )
    subscription_payment_reminder_delay = fields.Integer(
        string="Payment Reminder Delay (Days)",
        config_parameter="sale_subscription.payment_reminder_delay",
        default=7,
    )
