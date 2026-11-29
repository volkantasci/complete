# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompleteRentalOrder(models.Model):
    _name = "complete.rental.order"
    _description = "Rental Agreement Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    reference = fields.Char(string="Reference", default="New", readonly=True, copy=False)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        default=lambda self: self.env.user,
        tracking=True,
    )
    pickup_date = fields.Datetime(string="Scheduled Pickup", required=True, tracking=True)
    return_date = fields.Datetime(string="Scheduled Return", required=True, tracking=True)
    actual_pickup_date = fields.Datetime(string="Actual Pickup", readonly=True, copy=False)
    actual_return_date = fields.Datetime(string="Actual Return", readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ("draft", "Quotation"),
            ("confirmed", "Reserved"),
            ("picked_up", "Picked Up"),
            ("returned", "Returned"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name="complete.rental.line",
        inverse_name="order_id",
        string="Rental Items",
    )
    subtotal_amount = fields.Monetary(
        string="Rental Subtotal",
        compute="_compute_totals",
        store=True,
        currency_field="currency_id",
    )
    late_fee_amount = fields.Monetary(
        string="Late Return Fees",
        compute="_compute_totals",
        store=True,
        currency_field="currency_id",
    )
    total_amount = fields.Monetary(
        string="Total Amount",
        compute="_compute_totals",
        store=True,
        currency_field="currency_id",
    )
    invoice_id = fields.Many2one(
        comodel_name="account.move",
        string="Customer Invoice",
        readonly=True,
        copy=False,
    )
    notes = fields.Text()

    @api.depends("line_ids.subtotal", "line_ids.late_fee")
    def _compute_totals(self):
        for order in self:
            sub = round(sum(order.line_ids.mapped("subtotal")), 2)
            late = round(sum(order.line_ids.mapped("late_fee")), 2)
            order.subtotal_amount = sub
            order.late_fee_amount = late
            order.total_amount = round(sub + late, 2)

    @api.constrains("pickup_date", "return_date")
    def _check_dates(self):
        for order in self:
            if order.pickup_date and order.return_date and order.return_date <= order.pickup_date:
                raise ValidationError(
                    self.env._("Scheduled Return must be strictly after Scheduled Pickup.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("reference", "New") == "New":
                vals["reference"] = seq.next_by_code("complete.rental.order") or "RNT/00001"
        return super().create(vals_list)

    def _check_fleet_availability(self):
        self.ensure_one()
        Line = self.env["complete.rental.line"]
        for line in self.line_ids:
            tmpl = line.product_id.product_tmpl_id
            fleet_cap = tmpl.rental_fleet_qty
            if fleet_cap <= 0:
                continue
            overlapping = Line.search(
                [
                    ("order_id", "!=", self.id),
                    ("order_id.company_id", "=", self.company_id.id),
                    ("order_id.state", "in", ("confirmed", "picked_up")),
                    ("product_id", "=", line.product_id.id),
                    ("order_id.pickup_date", "<", self.return_date),
                    ("order_id.return_date", ">", self.pickup_date),
                ]
            )
            reserved_qty = sum(overlapping.mapped("quantity"))
            if reserved_qty + line.quantity > fleet_cap:
                raise ValidationError(
                    self.env._(
                        "Insufficient rental availability for '%(prod)s': "
                        "requested %(req).1f, available %(avail).1f of %(cap).1f.",
                        prod=line.product_id.display_name,
                        req=line.quantity,
                        avail=max(0.0, fleet_cap - reserved_qty),
                        cap=fleet_cap,
                    )
                )

    def action_confirm(self):
        for order in self:
            if order.state != "draft":
                raise UserError(self.env._("Only draft rental orders can be confirmed."))
            if not order.line_ids:
                raise UserError(self.env._("Add at least one rental line before confirming."))
            order._check_fleet_availability()
            order.write({"state": "confirmed"})
        return True

    def action_register_pickup(self, pickup_dt=None):
        for order in self:
            if order.state != "confirmed":
                raise UserError(self.env._("Only reserved rental orders can be picked up."))
            order.write(
                {
                    "state": "picked_up",
                    "actual_pickup_date": pickup_dt or fields.Datetime.now(),
                }
            )
        return True

    def action_register_return(self, return_dt=None):
        for order in self:
            if order.state != "picked_up":
                raise UserError(self.env._("Only picked-up rental orders can be returned."))
            actual_ret = return_dt or fields.Datetime.now()
            overdue_days = 0
            if actual_ret > order.return_date:
                overdue_hours = (actual_ret - order.return_date).total_seconds() / 3600.0
                overdue_days = math.ceil(overdue_hours / 24.0)
            for line in order.line_ids:
                daily_fee = line.product_id.product_tmpl_id.rental_late_fee_daily
                line.late_fee = round(overdue_days * daily_fee * line.quantity, 2)
            order.write({"state": "returned", "actual_return_date": actual_ret})
        return True

    def action_cancel(self):
        for order in self:
            if order.state == "returned":
                raise UserError(self.env._("Returned rental orders cannot be cancelled."))
            order.write({"state": "cancelled"})
        return True

    def action_create_invoice(self):
        self.ensure_one()
        if self.state not in ("confirmed", "picked_up", "returned"):
            raise UserError(self.env._("Confirm the rental order before invoicing."))
        if self.invoice_id:
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "res_id": self.invoice_id.id,
                "view_mode": "form",
            }
        inv_lines = []
        for line in self.line_ids:
            inv_lines.append(
                Command.create(
                    {
                        "product_id": line.product_id.id,
                        "name": f"[Rental {self.reference}] {line.product_id.display_name}",
                        "quantity": line.quantity,
                        "price_unit": line.unit_rental_charge,
                    }
                )
            )
            if line.late_fee > 0:
                inv_lines.append(
                    Command.create(
                        {
                            "name": f"Late Return Fee - {line.product_id.display_name}",
                            "quantity": 1.0,
                            "price_unit": line.late_fee,
                        }
                    )
                )
        move = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner_id.id,
                "company_id": self.company_id.id,
                "invoice_origin": self.reference,
                "invoice_line_ids": inv_lines,
            }
        )
        self.invoice_id = move.id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rental Invoice"),
            "res_model": "account.move",
            "res_id": move.id,
            "view_mode": "form",
        }


class CompleteRentalLine(models.Model):
    _name = "complete.rental.line"
    _description = "Rental Agreement Line"
    _order = "sequence, id"

    order_id = fields.Many2one(
        comodel_name="complete.rental.order",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        required=True,
    )
    quantity = fields.Float(default=1.0, required=True)
    pricing_id = fields.Many2one(
        comodel_name="complete.rental.pricing",
        string="Pricing Tier",
        compute="_compute_pricing",
        store=True,
        readonly=False,
    )
    unit_rental_charge = fields.Float(
        string="Unit Charge",
        compute="_compute_charge",
        store=True,
        readonly=False,
        digits="Product Price",
    )
    subtotal = fields.Float(
        string="Subtotal",
        compute="_compute_subtotal",
        store=True,
        digits=(16, 2),
    )
    late_fee = fields.Float(string="Late Fee", default=0.0, digits=(16, 2))

    @api.depends("product_id", "order_id.pickup_date", "order_id.return_date")
    def _compute_pricing(self):
        for line in self:
            if (
                not line.product_id
                or not line.order_id.pickup_date
                or not line.order_id.return_date
            ):
                continue
            tiers = line.product_id.product_tmpl_id.rental_pricing_ids
            if not tiers:
                continue
            hours = max(
                1.0,
                (line.order_id.return_date - line.order_id.pickup_date).total_seconds() / 3600.0,
            )
            best = min(tiers, key=lambda t: t.compute_charge_for_hours(hours))
            line.pricing_id = best.id

    @api.depends("pricing_id", "product_id", "order_id.pickup_date", "order_id.return_date")
    def _compute_charge(self):
        for line in self:
            if not line.order_id.pickup_date or not line.order_id.return_date:
                line.unit_rental_charge = 0.0
                continue
            hours = max(
                1.0,
                (line.order_id.return_date - line.order_id.pickup_date).total_seconds() / 3600.0,
            )
            if line.pricing_id:
                line.unit_rental_charge = line.pricing_id.compute_charge_for_hours(hours)
            elif line.product_id:
                days = math.ceil(hours / 24.0)
                line.unit_rental_charge = round(days * line.product_id.lst_price, 2)
            else:
                line.unit_rental_charge = 0.0

    @api.depends("quantity", "unit_rental_charge")
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = round(line.quantity * line.unit_rental_charge, 2)
