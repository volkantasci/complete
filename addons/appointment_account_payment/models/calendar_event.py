# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    appointment_invoice_id = fields.Many2one(
        "account.move",
        string="Booking Invoice",
        readonly=True,
        copy=False,
        index="btree_not_null",
        ondelete="set null",
    )
    appointment_payment_status = fields.Selection(
        [
            ("none", "No payment required"),
            ("pending", "Payment pending"),
            ("paid", "Paid"),
        ],
        string="Booking Payment",
        compute="_compute_appointment_payment_status",
    )
    appointment_payment_pending = fields.Boolean(
        string="Payment Pending", compute="_compute_appointment_payment_status"
    )

    @api.depends(
        "appointment_type_id.has_payment_step",
        "appointment_type_id.manage_capacity",
        "appointment_invoice_id.state",
        "appointment_invoice_id.payment_state",
        "appointment_invoice_id.amount_total",
    )
    def _compute_appointment_payment_status(self):
        for event in self:
            invoice = event.appointment_invoice_id
            status = "none"
            pending = False
            if event.appointment_type_id.has_payment_step:
                if invoice and invoice.state != "cancel":
                    paid = invoice.payment_state in ("paid", "in_payment") or (
                        invoice.state == "posted" and invoice.amount_residual <= 0
                    )
                    if invoice.amount_total <= 0 and invoice.state == "posted":
                        paid = True
                    status = "paid" if paid else "pending"
                    pending = not paid
                elif not invoice and event.appointment_type_id._get_booking_payment_amount() > 0:
                    status = "pending"
                    pending = True
            event.appointment_payment_status = status
            event.appointment_payment_pending = pending

    @api.constrains("appointment_status", "appointment_invoice_id")
    def _check_payment_before_confirm(self):
        for event in self:
            if (
                event.appointment_status in ("booked", "attended")
                and event.appointment_payment_pending
                and event.appointment_invoice_id
            ):
                raise ValidationError(
                    _(
                        "The booking payment must be completed before the appointment "
                        "can be confirmed."
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        if not self.env.context.get("appointment_skip_payment"):
            events._appointment_account_payment_setup()
        return events

    def _appointment_account_payment_setup(self):
        for event in self:
            app_type = event.appointment_type_id
            if not app_type or not app_type.has_payment_step:
                continue
            if event.appointment_invoice_id or event.appointment_status == "cancelled":
                continue
            amount = app_type._get_booking_payment_amount(event.total_capacity_reserved or 1)
            if amount <= 0:
                continue
            invoice = event._appointment_create_booking_invoice(amount)
            event.sudo().write(
                {"appointment_invoice_id": invoice.id, "appointment_status": "request"}
            )

    def _appointment_create_booking_invoice(self, amount):
        self.ensure_one()
        app_type = self.appointment_type_id
        partner = self.appointment_booker_id or self.partner_ids[:1]
        if not partner:
            raise ValidationError(_("A booker contact is required to invoice an appointment."))
        if not self.env["account.journal"].search(
            [("company_id", "=", self.env.company.id), ("type", "=", "sale")], limit=1
        ):
            raise UserError(
                _("Configure accounting before booking appointments that require payment.")
            )
        quantity = (self.total_capacity_reserved or 1) if app_type.manage_capacity else 1
        invoice = self.env["account.move"].sudo().create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "invoice_origin": self.display_name,
                "invoice_date": fields.Date.context_today(self),
                "invoice_date_due": fields.Date.context_today(self),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": app_type.product_id.id,
                            "name": app_type.product_id.display_name,
                            "quantity": quantity,
                            "price_unit": app_type.product_id.list_price,
                            "tax_ids": [Command.set(app_type.product_id.taxes_id.ids)],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    def action_appointment_pay(self):
        self.ensure_one()
        invoice = self.appointment_invoice_id
        if not invoice:
            return False
        return {
            "type": "ir.actions.act_url",
            "url": invoice.get_portal_url(),
            "target": "self",
        }

    def _appointment_confirm_on_payment(self):
        for event in self:
            if (
                event.appointment_invoice_id
                and event.appointment_payment_status == "paid"
                and event.appointment_status == "request"
                and event.active
            ):
                event.sudo().write({"appointment_status": "booked"})
                event.sudo().message_post(
                    body=_(
                        "Payment received for booking invoice %s.",
                        event.appointment_invoice_id.name or event.appointment_invoice_id.id,
                    )
                )

    @api.model
    def _cron_sync_paid_appointment_bookings(self):
        events = self.sudo().search(
            [
                ("active", "=", True),
                ("appointment_type_id.has_payment_step", "=", True),
                ("appointment_status", "=", "request"),
                ("appointment_invoice_id", "!=", False),
            ]
        )
        events._appointment_confirm_on_payment()
        return True
