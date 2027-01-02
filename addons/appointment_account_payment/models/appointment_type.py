# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AppointmentType(models.Model):
    _inherit = "appointment.type"

    has_payment_step = fields.Boolean(
        string="Up-front Payment",
        default=False,
        help="Require customers to pay at the time of booking.",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Booking Product",
        domain=[("type", "=", "service"), ("sale_ok", "=", True), ("service_tracking", "=", "no")],
        default=lambda self: self._default_booking_product(),
        help="Service product charged for the booking; its sales price is the booking fee.",
    )
    product_currency_id = fields.Many2one(
        related="product_id.currency_id",
        string="Booking Product Currency",
    )

    @api.model
    def _default_booking_product(self):
        return self.env.ref(
            "appointment_account_payment.product_booking_fees", raise_if_not_found=False
        )

    @api.constrains("has_payment_step", "product_id")
    def _check_upfront_payment_product(self):
        for app_type in self:
            if app_type.has_payment_step and not app_type.product_id:
                raise ValidationError(
                    _("Select a Booking Product when Up-front Payment is enabled.")
                )

    def _get_booking_payment_amount(self, asked_capacity=1):
        """Return the fee to charge for a booking (per seat when capacity is managed)."""
        self.ensure_one()
        if not self.has_payment_step or not self.product_id:
            return 0.0
        quantity = asked_capacity if self.manage_capacity else 1
        price = self.product_id.list_price
        return self.product_id.currency_id.round(price * float(quantity or 1))

    def _get_default_appointment_status(
        self, start_utc, stop_utc, asked_capacity=1, exclude_event_id=None
    ):
        """Bookings of an up-front payment type stay pending until the invoice is paid."""
        if self.has_payment_step and self._get_booking_payment_amount(asked_capacity) > 0:
            return "request"
        return super()._get_default_appointment_status(
            start_utc, stop_utc, asked_capacity=asked_capacity, exclude_event_id=exclude_event_id
        )

    def action_configure_payment_providers(self):
        self.ensure_one()
        return self.env["ir.actions.actions"]._for_xml_id("payment.action_payment_provider")
