# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import fields, models


class ProductTemplateRental(models.Model):
    _inherit = "product.template"

    is_rentable = fields.Boolean(string="Can Be Rented", default=False)
    rental_fleet_qty = fields.Float(
        string="Rental Fleet Quantity",
        default=1.0,
        help="Total rentable units available concurrently for availability checks.",
    )
    rental_late_fee_daily = fields.Float(
        string="Late Return Fee (Per Day)",
        digits="Product Price",
        default=0.0,
    )
    rental_pricing_ids = fields.One2many(
        comodel_name="complete.rental.pricing",
        inverse_name="product_tmpl_id",
        string="Rental Pricing Tiers",
    )


class CompleteRentalPricing(models.Model):
    _name = "complete.rental.pricing"
    _description = "Rental Period Pricing Rule"
    _order = "period_unit, duration, id"

    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        required=True,
        ondelete="cascade",
        index=True,
    )
    duration = fields.Integer(string="Period Length", default=1, required=True)
    period_unit = fields.Selection(
        selection=[
            ("hour", "Hour(s)"),
            ("day", "Day(s)"),
            ("week", "Week(s)"),
            ("month", "Month(s)"),
        ],
        default="day",
        required=True,
    )
    price = fields.Float(string="Rental Rate", digits="Product Price", required=True)
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        default=lambda self: self.env.company.currency_id,
    )

    def _period_hours(self) -> float:
        self.ensure_one()
        unit_hours = {"hour": 1.0, "day": 24.0, "week": 168.0, "month": 720.0}
        return max(1.0, float(self.duration) * unit_hours[self.period_unit])

    def compute_charge_for_hours(self, total_hours: float) -> float:
        """Compute rental charge by rounding up to whole pricing periods."""
        self.ensure_one()
        if total_hours <= 0:
            return 0.0
        periods = math.ceil(total_hours / self._period_hours())
        return round(periods * self.price, 2)
