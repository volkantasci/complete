# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    referrer_id = fields.Many2one(comodel_name="res.partner",
        string="Referrer",
        domain=[("grade_id", "!=", False)],
        index="btree_not_null",
        tracking=True,
        groups="base.group_user",
    )
    commission_plan_frozen = fields.Boolean(string="Freeze Plan",
        tracking=True,
        groups="base.group_user",
    )
    commission_plan_id = fields.Many2one(comodel_name="commission.plan",
        string="Commission Plan",
        compute="_compute_commission_plan",
        inverse="_set_commission_plan",
        store=True,
        tracking=True,
        groups="base.group_user",
    )
    commission = fields.Monetary(
        string="Referrer Commission",
        currency_field="currency_id",
        compute="_compute_commission",
        groups="base.group_user",
    )

    @api.depends(
        "referrer_id",
        "referrer_id.commission_plan_id",
        "commission_plan_frozen",
        "is_subscription",
        "state",
    )
    def _compute_commission_plan(self) -> None:
        for order in self:
            if order.commission_plan_frozen:
                if not order.commission_plan_id:
                    order.commission_plan_id = order.referrer_id.commission_plan_id
                continue
            if not order.referrer_id:
                order.commission_plan_id = False
            elif order.is_subscription or order.state in ("draft", "sent"):
                order.commission_plan_id = order.referrer_id.commission_plan_id
            else:
                order.commission_plan_id = (
                    order.commission_plan_id or order.referrer_id.commission_plan_id
                )

    def _set_commission_plan(self) -> None:
        for order in self:
            if order.commission_plan_id != order.referrer_id.commission_plan_id:
                order.commission_plan_frozen = True

    @api.depends(
        "referrer_id",
        "commission_plan_id",
        "currency_id",
        "pricelist_id",
        "sale_order_template_id",
        "order_line.price_subtotal",
        "order_line.product_id",
        "order_line.product_id.categ_id",
        "order_line.display_type",
        "commission_plan_id.commission_rule_ids.rate",
        "commission_plan_id.commission_rule_ids.is_capped",
        "commission_plan_id.commission_rule_ids.max_commission",
        "commission_plan_id.commission_rule_ids.sequence",
        "commission_plan_id.commission_rule_ids.product_id",
        "commission_plan_id.commission_rule_ids.category_id",
        "commission_plan_id.commission_rule_ids.template_id",
        "commission_plan_id.commission_rule_ids.pricelist_id",
    )
    def _compute_commission(self) -> None:
        for order in self:
            order.commission = order._calculate_commission()

    def _calculate_commission(self):
        self.ensure_one()
        plan = self.commission_plan_id
        if not self.referrer_id or not plan:
            return 0.0
        rule_totals = {}
        for line in self.order_line.filtered(lambda line: not line.display_type):
            rule = plan._match_rules(
                line.product_id,
                self.sale_order_template_id,
                self.pricelist_id,
            )
            if not rule:
                continue
            amount = self.currency_id.round(line.price_subtotal * rule.rate / 100.0)
            if rule.id not in rule_totals:
                rule_totals[rule.id] = [rule, 0.0]
            rule_totals[rule.id][1] += amount
        total = 0.0
        for rule, amount in rule_totals.values():
            if rule.is_capped:
                amount = min(amount, rule.max_commission or 0.0)
            total += amount
        return self.currency_id.round(total)

    def write(self, vals):
        if vals.get("commission_plan_frozen") and not vals.get("commission_plan_id"):
            orders_without_plan = self.filtered(
                lambda order: order.referrer_id and not order.commission_plan_id
            )
            if orders_without_plan:
                for order in orders_without_plan:
                    order_vals = dict(vals)
                    order_vals["commission_plan_id"] = order.referrer_id.commission_plan_id.id
                    super(SaleOrder, order).write(order_vals)
                remaining = self - orders_without_plan
                if remaining:
                    return super(SaleOrder, remaining).write(vals)
                return True
        return super().write(vals)

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        values["referrer_id"] = self.referrer_id.id
        return values

    def _prepare_upsell_renew_order_values(self):
        self.ensure_one()
        referrer = self.referrer_id
        plan = self.commission_plan_id
        frozen = self.commission_plan_frozen
        if referrer and plan and plan != referrer.commission_plan_id:
            frozen = True
        return {
            "referrer_id": referrer.id,
            "commission_plan_id": plan.id,
            "commission_plan_frozen": frozen,
        }

    def prepare_upsell_order(self) -> dict:
        action = super().prepare_upsell_order()
        if action and action.get("res_id"):
            child = self.env["sale.order"].browse(action["res_id"])
            child.write(self._prepare_upsell_renew_order_values())
        return action

    def prepare_renewal_order(self) -> dict:
        action = super().prepare_renewal_order()
        if action and action.get("res_id"):
            child = self.env["sale.order"].browse(action["res_id"])
            child.write(self._prepare_upsell_renew_order_values())
        return action

    def _add_partnership(self):
        result = super()._add_partnership()
        for order in self:
            if order.assigned_grade_id:
                partner = order.partner_id.commercial_partner_id
                partner.commission_plan_id = order.assigned_grade_id.default_commission_plan_id
        return result

    def _remove_partnership(self) -> None:
        if hasattr(super(), "_remove_partnership"):
            super()._remove_partnership()
        for order in self:
            partner = order.partner_id.commercial_partner_id
            assigned_grade = order.assigned_grade_id
            if (
                assigned_grade
                and partner.commission_plan_id
                and partner.commission_plan_id == assigned_grade.default_commission_plan_id
            ):
                partner.commission_plan_id = False

    def action_cancel(self):
        result = super().action_cancel()
        self._remove_partnership()
        return result

    def set_close(self, *args, **kwargs) -> object:
        result = super().set_close(*args, **kwargs)
        self._remove_partnership()
        return result

    def set_open(self):
        result = super().set_open()
        self._add_partnership()
        return result
