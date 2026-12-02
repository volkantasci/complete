# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL

from ..models.sale_order_log import LOG_EVENT_TYPES, SUBSCRIPTION_STATES


class SaleOrderLogReport(models.Model):
    _name = "sale.order.log.report"
    _description = "Subscription MRR Log Analysis"
    _auto = False
    _order = "event_date desc, id desc"

    order_id = fields.Many2one(comodel_name="sale.order", string="Subscription", readonly=True)
    origin_order_id = fields.Many2one(
        comodel_name="sale.order", string="First Contract", readonly=True
    )
    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer", readonly=True)
    user_id = fields.Many2one(comodel_name="res.users", string="Salesperson", readonly=True)
    team_id = fields.Many2one(comodel_name="crm.team", string="Sales Team", readonly=True)
    plan_id = fields.Many2one(
        comodel_name="sale.subscription.plan", string="Recurring Plan", readonly=True
    )
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    currency_id = fields.Many2one(comodel_name="res.currency", string="Currency", readonly=True)
    event_type = fields.Selection(selection=LOG_EVENT_TYPES, string="Event Type", readonly=True)
    event_date = fields.Date(string="Event Date", readonly=True)
    effective_date = fields.Date(string="Effective Date", readonly=True)
    subscription_state = fields.Selection(
        selection=SUBSCRIPTION_STATES, string="Subscription Status", readonly=True
    )
    recurring_monthly = fields.Monetary(string="MRR", readonly=True)
    recurring_yearly = fields.Monetary(string="ARR", readonly=True)
    mrr_change_normalized = fields.Monetary(string="MRR Change", readonly=True)
    arr_change_normalized = fields.Monetary(string="ARR Change", readonly=True)
    contract_number = fields.Integer(string="Contracts", readonly=True)

    @property
    def _table_sql(self) -> SQL:
        return SQL(
            """
            (
                SELECT
                    sol.id AS id,
                    sol.order_id AS order_id,
                    sol.origin_order_id AS origin_order_id,
                    so.partner_id AS partner_id,
                    sol.user_id AS user_id,
                    sol.team_id AS team_id,
                    sol.plan_id AS plan_id,
                    sol.company_id AS company_id,
                    sol.currency_id AS currency_id,
                    sol.event_type AS event_type,
                    sol.event_date AS event_date,
                    sol.effective_date AS effective_date,
                    sol.subscription_state AS subscription_state,
                    COALESCE(sol.recurring_monthly, 0.0) AS recurring_monthly,
                    COALESCE(sol.recurring_monthly, 0.0) * 12.0 AS recurring_yearly,
                    COALESCE(sol.amount_signed, 0.0) AS mrr_change_normalized,
                    COALESCE(sol.amount_signed, 0.0) * 12.0 AS arr_change_normalized,
                    CASE
                        WHEN sol.event_type = '0_creation' THEN 1
                        WHEN sol.event_type = '2_churn' THEN -1
                        ELSE 0
                    END AS contract_number
                FROM sale_order_log sol
                JOIN sale_order so ON so.id = sol.order_id
            )
            """
        )
