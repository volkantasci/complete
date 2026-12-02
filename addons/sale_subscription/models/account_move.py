# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    subscription_id = fields.Many2one(
        comodel_name="sale.order",
        string="Subscription",
        index=True,
        copy=False,
    )
    subscription_mrr = fields.Monetary(
        string="Subscription MRR",
        currency_field="company_currency_id",
        copy=False,
    )
