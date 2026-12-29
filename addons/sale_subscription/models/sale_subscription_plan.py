# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import SQL

BILLING_UNIT_SELECTION = [
    ("week", "Weeks"),
    ("month", "Months"),
    ("year", "Years"),
]

BILLING_UNIT_SINGULAR = {
    "week": "Week",
    "month": "Month",
    "year": "Year",
}

MONTHLY_CONVERSION = {
    "week": 30.437 / 7.0,
    "month": 1.0,
    "year": 1.0 / 12.0,
}


def _plan_pricing_rule_predicate(item):
    return not item.product_tmpl_id or item.product_tmpl_id.active


def _plan_pricing_rule_sql(table):
    template_column = table.product_tmpl_id
    return SQL(
        "%s IS NOT NULL AND EXISTS ("
        "SELECT 1 FROM product_template pt "
        "WHERE pt.id = %s AND pt.active IS TRUE)",
        template_column,
        template_column,
    )


def _get_plan_pricing_rule_domain(model):
    return Domain("plan_id", "!=", False) & (
        Domain("product_tmpl_id", "=", False)
        | Domain("product_tmpl_id", "!=", False)
        & Domain.custom(
            to_sql=_plan_pricing_rule_sql,
            predicate=_plan_pricing_rule_predicate,
        )
    )


class PlanPricingRuleOne2many(fields.One2many):
    """Plan recurring rules: SQL-optimized server domain, plain client domain."""

    def _internal_description_domain_raw(self, env):
        return [
            ("plan_id", "!=", False),
            "|",
            ("product_tmpl_id", "=", False),
            ("product_tmpl_id.active", "=", True),
        ]

    def get_comodel_domain(self, model):
        return _get_plan_pricing_rule_domain(model)


class SaleSubscriptionPlan(models.Model):
    _name = "sale.subscription.plan"
    _description = "Subscription Recurring Plan"
    _order = "sequence, id"

    active = fields.Boolean(default=True)
    name = fields.Char(string="Plan Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", string="Company", index=True)
    billing_period_value = fields.Integer(string="Billing Period Value", required=True, default=1)
    billing_period_unit = fields.Selection(
        BILLING_UNIT_SELECTION, string="Billing Period Unit", required=True, default="month"
    )
    billing_period_display = fields.Char(
        string="Billing Period", compute="_compute_billing_period_display"
    )
    billing_period_display_sentence = fields.Char(
        string="Billing Period Sentence", compute="_compute_billing_period_phrases"
    )
    delivery_period_display = fields.Char(
        string="Delivery Period", compute="_compute_billing_period_phrases"
    )
    billing_first_day = fields.Boolean(string="Align to First Day of Period", default=False)
    auto_close_limit = fields.Integer(
        string="Automatic Closing (Days)",
        default=15,
        help="Automatically close unpaid overdue subscriptions after this many days.",
    )
    invoice_mail_template_id = fields.Many2one(
        "mail.template",
        string="Invoice Email Template",
        domain="[('model', '=', 'account.move')]",
    )
    user_closable = fields.Boolean(string="Closable by Customer", default=False)
    user_closable_options = fields.Selection(
        [("at_date", "Immediately"), ("end_of_period", "At End of Billing Period")],
        string="Customer Closure Mode",
        default="at_date",
    )
    pausable_by_user = fields.Boolean(string="Pausable by Customer", default=False)
    user_extend = fields.Boolean(string="Renewable by Customer", default=False)
    user_quantity = fields.Boolean(string="Quantity Editable by Customer", default=False)
    related_plan_id = fields.Many2many(
        "sale.subscription.plan",
        "sale_subscription_plan_related_rel",
        "plan_id",
        "related_plan_id",
        string="Related Plans",
    )
    subscription_rule_ids = PlanPricingRuleOne2many(
        "product.pricelist.item",
        "plan_id",
        string="Recurring Pricing Rules",
        domain=_get_plan_pricing_rule_domain,
    )
    active_subs_count = fields.Integer(
        string="Active Subscriptions",
        compute="_calc_plan_usage_counts",
    )
    subscription_line_count = fields.Integer(
        string="Active Subscription Lines",
        compute="_calc_plan_usage_counts",
    )

    @api.constrains("billing_period_value", "auto_close_limit")
    def _validate_positive_periods(self):
        for rec in self:
            if rec.billing_period_value <= 0:
                raise ValidationError(_("Billing period value must be strictly positive."))
            if rec.auto_close_limit < 0:
                raise ValidationError(_("Automatic closing delay cannot be negative."))

    @api.depends("billing_period_value", "billing_period_unit")
    def _compute_billing_period_display(self):
        plural_map = dict(BILLING_UNIT_SELECTION)
        for rec in self:
            qty = rec.billing_period_value or 1
            lbl = (
                BILLING_UNIT_SINGULAR.get(rec.billing_period_unit, "Month")
                if qty == 1
                else plural_map.get(rec.billing_period_unit, "Months")
            )
            rec.billing_period_display = f"{qty} {lbl}"

    @api.depends("billing_period_value", "billing_period_unit")
    def _compute_billing_period_phrases(self):
        for rec in self:
            qty = max(rec.billing_period_value or 1, 1)
            unit = rec.billing_period_unit or "month"
            if qty == 1:
                billing_labels = {
                    "week": _("per week"),
                    "month": _("per month"),
                    "year": _("per year"),
                }
                delivery_labels = {
                    "week": _("Deliver every week"),
                    "month": _("Deliver every month"),
                    "year": _("Deliver every year"),
                }
                rec.billing_period_display_sentence = billing_labels.get(unit, _("per month"))
                rec.delivery_period_display = delivery_labels.get(unit, _("Deliver every month"))
            else:
                billing_plural = {
                    "week": _("per %s weeks", qty),
                    "month": _("per %s months", qty),
                    "year": _("per %s years", qty),
                }
                delivery_plural = {
                    "week": _("Deliver every %s weeks", qty),
                    "month": _("Deliver every %s months", qty),
                    "year": _("Deliver every %s years", qty),
                }
                rec.billing_period_display_sentence = billing_plural.get(
                    unit, _("per %s months", qty)
                )
                rec.delivery_period_display = delivery_plural.get(
                    unit, _("Deliver every %s months", qty)
                )

    def _calc_plan_usage_counts(self):
        Order = self.env["sale.order"]
        Line = self.env["sale.order.line"]
        if not self.ids:
            for rec in self:
                rec.active_subs_count = 0
                rec.subscription_line_count = 0
            return
        sub_rows = Order._read_group(
            [
                ("plan_id", "in", self.ids),
                ("is_subscription", "=", True),
                ("subscription_state", "in", ("3_progress", "4_paused")),
            ],
            ["plan_id"],
            ["__count"],
        )
        sub_counts = {p.id: cnt for p, cnt in sub_rows}
        line_rows = Line._read_group(
            [
                ("order_id.plan_id", "in", self.ids),
                ("order_id.is_subscription", "=", True),
                ("order_id.subscription_state", "in", ("3_progress", "4_paused")),
                ("recurring_invoice", "=", True),
                ("display_type", "=", False),
            ],
            ["order_id.plan_id"],
            ["__count"],
        )
        line_counts = {p.id: cnt for p, cnt in line_rows}
        for rec in self:
            rec.active_subs_count = sub_counts.get(rec.id, 0)
            rec.subscription_line_count = line_counts.get(rec.id, 0)

    def _billing_relativedelta(self):
        self.ensure_one()
        val = max(self.billing_period_value or 1, 1)
        if self.billing_period_unit == "week":
            return relativedelta(weeks=val)
        if self.billing_period_unit == "year":
            return relativedelta(years=val)
        return relativedelta(months=val)

    def _monthly_factor(self):
        self.ensure_one()
        val = max(self.billing_period_value or 1, 1)
        return MONTHLY_CONVERSION.get(self.billing_period_unit, 1.0) / float(val)

    def action_open_active_sub(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "sale_subscription.sale_subscription_action"
        )
        action["domain"] = [
            ("plan_id", "=", self.id),
            ("is_subscription", "=", True),
            ("subscription_state", "in", ("3_progress", "4_paused")),
        ]
        action["context"] = {"default_plan_id": self.id, "default_is_subscription": True}
        return action

    def action_open_active_subscription_lines(self):
        self.ensure_one()
        return {
            "name": _("Active Subscription Lines — %s", self.name),
            "type": "ir.actions.act_window",
            "res_model": "sale.order.line",
            "view_mode": "list,form",
            "domain": [
                ("order_id.plan_id", "=", self.id),
                ("order_id.is_subscription", "=", True),
                ("order_id.subscription_state", "in", ("3_progress", "4_paused")),
                ("recurring_invoice", "=", True),
                ("display_type", "=", False),
            ],
        }
