# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.models import TableSQL
from odoo.tools import SQL

from ..models.sale_order_log import SUBSCRIPTION_STATES


class SaleSubscriptionReport(models.Model):
    _name = "sale.subscription.report"
    _inherit = "sale.report"
    _description = "Subscriptions Analysis Report"
    _auto = False

    is_subscription = fields.Boolean(string="Subscription", readonly=True)
    subscription_state = fields.Selection(
        selection=SUBSCRIPTION_STATES,
        string="Subscription Status",
        readonly=True,
    )
    plan_id = fields.Many2one(
        comodel_name="sale.subscription.plan",
        string="Recurring Plan",
        readonly=True,
    )
    template_id = fields.Many2one(
        comodel_name="sale.order.template",
        string="Quotation Template",
        readonly=True,
    )
    first_contract_date = fields.Date(string="First Contract Date", readonly=True)
    end_date = fields.Date(string="End Date", readonly=True)
    next_invoice_date = fields.Date(string="Next Invoice", readonly=True)
    close_reason_id = fields.Many2one(
        comodel_name="sale.order.close.reason",
        string="Close Reason",
        readonly=True,
    )
    recurring_monthly = fields.Monetary(string="MRR", readonly=True)
    recurring_yearly = fields.Monetary(string="ARR", readonly=True)
    recurring_total = fields.Monetary(string="Recurring Total", readonly=True)

    def _select_dict(self, table: TableSQL):
        sel = super()._select_dict(table)
        rate = SQL("%s / %s", table.consolidation_rate, table.order_id.currency_rate)
        sel.update(
            {
                "is_subscription": table.order_id.is_subscription,
                "subscription_state": table.order_id.subscription_state,
                "plan_id": table.order_id.plan_id,
                "template_id": table.order_id.sale_order_template_id,
                "first_contract_date": table.order_id.first_contract_date,
                "end_date": table.order_id.end_date,
                "next_invoice_date": table.order_id.next_invoice_date,
                "close_reason_id": table.order_id.close_reason_id,
                "recurring_monthly": SQL(
                    "COALESCE(SUM(%s), 0.0) * %s", table.recurring_monthly, rate
                ),
                "recurring_yearly": SQL(
                    "COALESCE(SUM(%s), 0.0) * 12.0 * %s", table.recurring_monthly, rate
                ),
                "recurring_total": SQL(
                    "COALESCE(SUM(CASE WHEN %s IS TRUE THEN %s ELSE 0.0 END), 0.0) * %s",
                    table.recurring_invoice,
                    table.price_subtotal,
                    rate,
                ),
            }
        )
        return sel

    def _groupby_list(self, table: TableSQL):
        grp = super()._groupby_list(table)
        grp.extend(
            [
                table.order_id.is_subscription,
                table.order_id.subscription_state,
                table.order_id.plan_id,
                table.order_id.sale_order_template_id,
                table.order_id.first_contract_date,
                table.order_id.end_date,
                table.order_id.next_invoice_date,
                table.order_id.close_reason_id,
            ]
        )
        if table.consolidation_rate != SQL("1") and table.consolidation_rate not in grp:
            grp.append(table.consolidation_rate)
        return grp
