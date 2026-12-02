# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

LOG_EVENT_TYPES = [
    ("0_creation", "New"),
    ("1_expansion", "Expansion"),
    ("15_contraction", "Contraction"),
    ("2_churn", "Churn"),
    ("3_transfer", "Transfer"),
]

SUBSCRIPTION_STATES = [
    ("1_draft", "Quotation"),
    ("2_renewal", "Renewal Quotation"),
    ("3_progress", "In Progress"),
    ("4_paused", "Paused"),
    ("5_renewed", "Renewed"),
    ("6_churn", "Churned"),
    ("7_upsell", "Upsell"),
]


class SaleOrderLog(models.Model):
    _name = "sale.order.log"
    _description = "Subscription MRR Event Log"
    _order = "event_date desc, id desc"

    order_id = fields.Many2one(
        "sale.order", string="Subscription", required=True, ondelete="cascade", index=True
    )
    origin_order_id = fields.Many2one("sale.order", string="First Contract", index=True)
    user_id = fields.Many2one("res.users", string="Salesperson", index=True)
    team_id = fields.Many2one("crm.team", string="Sales Team", index=True)
    plan_id = fields.Many2one("sale.subscription.plan", string="Recurring Plan", index=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    event_type = fields.Selection(LOG_EVENT_TYPES, string="Event Type", required=True, index=True)
    event_date = fields.Date(
        string="Event Date", required=True, default=fields.Date.context_today, index=True
    )
    effective_date = fields.Date(
        string="Effective Date", default=fields.Date.context_today, index=True
    )
    recurring_monthly = fields.Monetary(string="MRR", currency_field="currency_id")
    amount_signed = fields.Monetary(string="MRR Change", currency_field="currency_id")
    subscription_state = fields.Selection(
        SUBSCRIPTION_STATES, string="Subscription Status", index=True
    )
