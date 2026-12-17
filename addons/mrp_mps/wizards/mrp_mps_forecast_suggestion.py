# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

PERIOD_SCALE_KEYS = {
    "year": 12.0,
    "month": 1.0,
    "week": 7.0 / (365.25 / 12.0),
    "day": 1.0 / (365.25 / 12.0),
}

BASIS_TO_MONTHLY_CONTEXT = {
    "30_days": "actual_demand",
    "three_months": "three_months",
    "one_year": "one_year",
}


class MrpMpsForecastSuggestion(models.TransientModel):
    _name = "mrp.mps.forecast.suggestion"
    _description = "Suggest Forecasted Demand"

    mrp_mps_ids = fields.Many2many(
        comodel_name="mrp.production.schedule",
        string="Production Schedules",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        compute="_compute_product_id",
    )
    period = fields.Integer(
        string="Period",
        default=1,
        help="One-based period index; zero applies the suggestion to every period.",
    )
    based_on = fields.Selection(
        selection=[
            ("actual_demand", "Actual Demand"),
            ("last_year", "Last Year"),
            ("30_days", "Last 30 Days"),
            ("three_months", "Last 3 Months"),
            ("one_year", "Last 12 Months"),
        ],
        string="Based on",
        required=True,
        default="last_year",
    )
    percent_factor = fields.Integer(
        string="Percentage",
        default=100,
        required=True,
    )
    quantity = fields.Float(
        string="Suggested Quantity",
        digits="Product Unit",
        compute="_compute_quantity",
    )
    quantity_before_scale = fields.Float(
        string="Base Quantity",
        digits="Product Unit",
        compute="_compute_quantity",
    )

    @api.constrains("percent_factor")
    def _check_percent_factor(self):
        for wizard in self:
            if wizard.percent_factor < 0:
                raise ValidationError(
                    _("The scaling percentage cannot be negative.")
                )

    @api.depends("mrp_mps_ids")
    def _compute_product_id(self):
        for wizard in self:
            if len(wizard.mrp_mps_ids) == 1:
                wizard.product_id = wizard.mrp_mps_ids.product_id
            else:
                wizard.product_id = False

    def _active_scale(self):
        self.ensure_one()
        return self.env.company.manufacturing_period or "month"

    def _schedule_rows(self, period_scale):
        self.ensure_one()
        schedule = self.mrp_mps_ids[:1]
        if not schedule:
            return []
        state = schedule.get_production_schedule_view_state(period_scale=period_scale)
        return (state.get(schedule.id) or {}).get("rows", [])

    def _monthly_base(self, schedule, period_scale):
        self.ensure_one()
        ctx_key = BASIS_TO_MONTHLY_CONTEXT.get(self.based_on, "actual_demand")
        product = schedule.product_id.with_context(
            suggest_based_on=ctx_key,
            warehouse_id=schedule.warehouse_id.id,
        )
        monthly = product.monthly_demand or 0.0
        factor = PERIOD_SCALE_KEYS.get(period_scale, 1.0)
        return monthly * factor

    def _get_suggestion_quantities(self, period_scale=None):
        """Return per-period base quantities (before percentage scaling)."""
        self.ensure_one()
        period_scale = period_scale or self._active_scale()
        schedule = self.mrp_mps_ids[:1]
        if not schedule:
            return []
        rows = self._schedule_rows(period_scale)
        if not rows:
            return []
        quantities = []
        if self.based_on in ("actual_demand", "last_year"):
            key = (
                "outgoing_qty"
                if self.based_on == "actual_demand"
                else "outgoing_qty_year_minus_1"
            )
            quantities = [row.get(key, 0.0) for row in rows]
        else:
            per_period = self._monthly_base(schedule, period_scale)
            quantities = [per_period for _row in rows]
        return quantities

    def _selected_indices(self, count):
        self.ensure_one()
        if not self.period:
            return list(range(count))
        index = int(self.period) - 1
        if index < 0 or index >= count:
            return []
        return [index]

    def _computed_totals(self):
        self.ensure_one()
        period_scale = self._active_scale()
        quantities = self._get_suggestion_quantities(period_scale)
        indices = self._selected_indices(len(quantities))
        before = sum(quantities[i] for i in indices)
        after = before * (self.percent_factor or 0) / 100.0
        return before, after

    @api.depends("mrp_mps_ids", "period", "based_on", "percent_factor")
    def _compute_quantity(self):
        for wizard in self:
            before, after = wizard._computed_totals()
            wizard.quantity_before_scale = before
            wizard.quantity = after

    def apply_forecast_quantity_suggestion(self):
        self.ensure_one()
        if self.percent_factor < 0:
            raise ValidationError(_("The scaling percentage cannot be negative."))
        period_scale = self.env.company.manufacturing_period or "month"
        quantities = self._get_suggestion_quantities(period_scale)
        indices = self._selected_indices(len(quantities))
        factor = (self.percent_factor or 0) / 100.0
        for schedule in self.mrp_mps_ids:
            for index in indices:
                base = quantities[index] if index < len(quantities) else 0.0
                target = base * factor
                rounded = schedule.uom_id.round(
                    target, rounding_method="UP"
                ) if target > 0 else 0.0
                schedule.set_forecast_qty(index, rounded, period_scale=period_scale)
        return {"type": "ir.actions.act_window_close"}

    @api.model
    def action_open_suggest_forecasted_form_view(self, mps_ids):
        return {
            "type": "ir.actions.act_window",
            "name": _("Suggest Forecasted Demand"),
            "res_model": "mrp.mps.forecast.suggestion",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_mrp_mps_ids": [(6, 0, list(mps_ids or []))],
                "default_period": 1,
                "default_based_on": "actual_demand",
            },
        }

