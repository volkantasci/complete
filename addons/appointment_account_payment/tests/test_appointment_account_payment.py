# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
import re
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAppointmentAccountPayment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Paid Staff",
                "login": "paid_staff_acc",
                "email": "paidstaff@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([cls.env.ref("appointment.group_appointment_user").id])],
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Consultation Fee",
                "type": "service",
                "sale_ok": True,
                "list_price": 75.0,
                "taxes_id": [Command.clear()],
            }
        )
        cls.paid_type = cls.env["appointment.type"].create(
            {
                "name": "Paid Consultation",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([cls.staff.id])],
                "auto_confirm": True,
                "has_payment_step": True,
                "product_id": cls.product.id,
            }
        )
        cls.free_type = cls.env["appointment.type"].create(
            {
                "name": "Free Consultation",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([cls.staff.id])],
                "auto_confirm": True,
            }
        )
        cls.booker = cls.env["res.partner"].create(
            {"name": "Payable Prospect", "email": "payable@example.com"}
        )
        cls.start = datetime.now() + timedelta(days=2)
        cls.stop = cls.start + timedelta(hours=1)

    def _event(self, app_type, **extra):
        vals = {
            "name": f"{self.booker.name} - {app_type.name}",
            "start": self.start,
            "stop": self.stop,
            "appointment_type_id": app_type.id,
            "appointment_booker_id": self.booker.id,
            "user_id": self.staff.id,
            "partner_ids": [Command.set([self.booker.id])],
        }
        vals.update(extra)
        return self.env["calendar.event"].create(vals)

    def test_option_flag_product_and_view(self):
        self.assertTrue(self.paid_type.has_payment_step)
        self.assertFalse(self.free_type.has_payment_step)
        self.assertEqual(self.paid_type.product_id, self.product)
        self.assertEqual(self.paid_type.product_currency_id, self.company.currency_id)
        default_product = self.env.ref("appointment_account_payment.product_booking_fees")
        self.assertEqual(default_product.type, "service")
        self.assertTrue(default_product.sale_ok)
        arch = self.env["appointment.type"].get_view(
            self.env.ref("appointment.appointment_type_view_form").id, "form"
        )["arch"]
        self.assertIn("has_payment_step", arch)
        self.assertIn("product_id", arch)
        self.assertIn("action_configure_payment_providers", arch)
        event_arch = self.env["calendar.event"].get_view(
            self.env.ref("calendar.view_calendar_event_form").id, "form"
        )["arch"]
        self.assertIn("appointment_invoice_id", event_arch)
        self.assertIn("appointment_payment_status", event_arch)

    def test_missing_product_validation(self):
        with self.assertRaises(ValidationError):
            self.env["appointment.type"].create(
                {
                    "name": "Broken Paid Type",
                    "appointment_duration": 1.0,
                    "appointment_tz": "UTC",
                    "schedule_based_on": "users",
                    "staff_user_ids": [Command.set([self.staff.id])],
                    "has_payment_step": True,
                    "product_id": False,
                }
            )

    def test_upfront_payment_creates_invoice_and_blocks_confirmation(self):
        event = self._event(self.paid_type)
        invoice = event.appointment_invoice_id
        self.assertTrue(invoice, "A booking invoice must be created for an up-front payment type")
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.partner_id, self.booker)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        self.assertEqual(invoice.invoice_line_ids.product_id, self.product)
        self.assertAlmostEqual(invoice.amount_total, 75.0, places=2)
        self.assertEqual(invoice.invoice_date_due, invoice.invoice_date)
        self.assertEqual(event.appointment_status, "request", "Unpaid bookings stay pending")
        self.assertEqual(event.appointment_payment_status, "pending")
        self.assertTrue(event.appointment_payment_pending)
        with self.assertRaises(ValidationError):
            event.action_set_appointment_booked()
        action = event.action_appointment_pay()
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertIn(f"/my/invoices/{invoice.id}", action["url"])
        self.assertIn("access_token=", action["url"])

    def test_free_type_creates_no_invoice(self):
        event = self._event(self.free_type)
        self.assertFalse(event.appointment_invoice_id)
        self.assertEqual(event.appointment_status, "booked")
        self.assertEqual(event.appointment_payment_status, "none")
        self.assertFalse(event.appointment_payment_pending)

    def test_paid_booking_confirms_and_locks_cancellation(self):
        event = self._event(self.paid_type)
        invoice = event.appointment_invoice_id
        register = self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids
        )
        wizard = register.create(
            {
                "journal_id": self.env["account.journal"]
                .search(
                    [("company_id", "=", self.company.id), ("type", "=", "bank")], limit=1
                )
                .id,
                "amount": invoice.amount_residual,
                "payment_date": invoice.invoice_date,
            }
        )
        wizard.action_create_payments()
        invoice.invalidate_recordset()
        self.assertIn(invoice.payment_state, ("in_payment", "paid"))
        self.assertEqual(self.env["account.payment"].search_count(
            [("reconciled_invoice_ids", "in", invoice.ids)]
        ), 1)
        event.invalidate_recordset()
        self.assertEqual(event.appointment_payment_status, "paid")
        self.assertFalse(event.appointment_payment_pending)
        self.assertEqual(event.appointment_status, "request")
        event._appointment_confirm_on_payment()
        self.assertEqual(event.appointment_status, "booked")
        self.env["calendar.event"]._cron_sync_paid_appointment_bookings()

    def test_capacity_pricing_per_seat(self):
        capacity_type = self.env["appointment.type"].create(
            {
                "name": "Paid Group Session",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
                "auto_confirm": True,
                "manage_capacity": True,
                "user_capacity": 4,
                "has_payment_step": True,
                "product_id": self.product.id,
            }
        )
        self.assertAlmostEqual(capacity_type._get_booking_payment_amount(1), 75.0)
        self.assertAlmostEqual(capacity_type._get_booking_payment_amount(3), 225.0)
        self.assertAlmostEqual(self.paid_type._get_booking_payment_amount(3), 75.0)
        event = self._event(capacity_type)
        self.assertTrue(event.appointment_invoice_id)
        self.assertAlmostEqual(event.appointment_invoice_id.amount_total, 75.0, places=2)


@tagged("post_install", "-at_install")
class TestAppointmentAccountPaymentHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.env.company.id), ("type", "=", "bank")], limit=1
        )
        cls.provider = cls.env["payment.provider"].search(
            [("code", "=", "demo")], limit=1
        ) or cls.env["payment.provider"].create(
            {
                "name": "Appointment Test Provider",
                "code": "none",
                "is_published": True,
                "company_id": cls.env.company.id,
            }
        )
        cls.provider.write({"journal_id": cls.bank_journal.id, "is_published": True})
        cls.pm = cls.env["payment.method"].create(
            {
                "name": "Appointment Test Method",
                "code": "apt_method",
                "active": True,
                "provider_id": cls.provider.id,
                "image": (
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB"
                    "9Y9Z2S0AAAAASUVORK5CYII="
                ),
            }
        )
        account_pm = cls.env["account.payment.method"].search([("code", "=", "manual")], limit=1)
        if not account_pm:
            account_pm = cls.env["account.payment.method"].create(
                {
                    "name": "Appointment Test PM",
                    "code": "manual",
                    "payment_type": "inbound",
                }
            )
        cls.env["account.payment.method.line"].search(
            [("payment_provider_id", "=", cls.provider.id)]
        ).unlink()
        cls.env["account.payment.method.line"].create(
            {
                "name": "Appointment Test Provider",
                "payment_method_id": account_pm.id,
                "journal_id": cls.bank_journal.id,
                "payment_provider_id": cls.provider.id,
            }
        )

    def setUp(self):
        super().setUp()
        self.staff = self.env["res.users"].create(
            {
                "name": "Paid HTTP Staff",
                "login": "paid_http_staff",
                "email": "paidhttp@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        self.product = self.env["product.product"].create(
            {
                "name": "HTTP Booking Fee",
                "type": "service",
                "sale_ok": True,
                "list_price": 40.0,
                "taxes_id": [Command.clear()],
            }
        )
        self.paid_type = self.env["appointment.type"].create(
            {
                "name": "Paid HTTP Appointment",
                "appointment_duration": 0.5,
                "slot_creation_interval": 0.5,
                "min_schedule_hours": 0.0,
                "min_cancellation_hours": 0.0,
                "max_schedule_days": 14,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
                "auto_confirm": True,
                "is_published": True,
                "has_payment_step": True,
                "product_id": self.product.id,
                "slot_ids": [
                    Command.clear(),
                    *[
                        Command.create({"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )

    def test_public_booking_redirects_to_payment_and_pays(self):
        min_dt = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
        rpc = self.opener.post(
            f"{self.base_url()}/appointment/{self.paid_type.id}/get_availability_data",
            data=json.dumps(
                {"jsonrpc": "2.0", "method": "call", "params": {"timezone": "UTC"}, "id": 1}
            ),
            headers={"Content-Type": "application/json"},
        )
        slot = None
        for month in rpc.json()["result"]["months"]:
            for week in month["weeks"]:
                for cell in week:
                    for candidate in cell["slots"]:
                        if candidate["utc_datetime"] >= min_dt:
                            slot = candidate
                            break
                    if slot:
                        break
                if slot:
                    break
            if slot:
                break
        self.assertTrue(slot)
        info_url = (
            f"/appointment/{self.paid_type.id}/info"
            f"?date_time={slot['utc_datetime'].replace(' ', '+')}"
            f"&duration=0.5&timezone=UTC&staff_user_id={self.staff.id}"
        )
        page = self.url_open(info_url)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Up-front payment required", page.text)
        csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text).group(1)
        submit = self.url_open(
            f"/appointment/{self.paid_type.id}/submit",
            data={
                "csrf_token": csrf,
                "datetime_str": slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff.id),
                "name": "Paying Visitor",
                "email": "payer@example.com",
            },
            allow_redirects=False,
        )
        self.assertEqual(submit.status_code, 303)
        location = submit.headers.get("Location", "")
        self.assertIn("/my/invoices/", location)
        match = re.search(r"/my/invoices/(\d+)", location)
        self.assertTrue(match)
        invoice = self.env["account.move"].browse(int(match.group(1)))
        self.assertEqual(invoice.state, "posted")
        event = self.env["calendar.event"].search(
            [("name", "ilike", "Paying Visitor")], limit=1
        )
        self.assertTrue(event)
        self.assertEqual(event.appointment_invoice_id, invoice)
        self.assertEqual(event.appointment_status, "request")
        portal = self.url_open(location)
        self.assertEqual(portal.status_code, 200)
        self.assertIn(invoice.name, portal.text)
        # Pay the invoice from the portal page -> draft transaction and redirect
        self.env["ir.config_parameter"].sudo().set_bool(
            "account_payment.enable_portal_payment", True
        )
        portal = self.url_open(location)
        self.assertIn("Pay Now", portal.text)
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": self.provider.id,
                "payment_method_id": self.pm.id,
                "amount": invoice.amount_residual,
                "currency_id": invoice.currency_id.id,
                "partner_id": invoice.partner_id.id,
                "reference": "APPT-PAY",
                "invoice_ids": [Command.set([invoice.id])],
                "operation": "online_direct",
                "state": "pending",
                "landing_route": invoice.get_portal_url(),
            }
        )
        self.assertFalse(tx.is_post_processed)
        # Simulate the provider confirming payment and post-processing.
        tx.with_context(payment_safe_write=True)._set_done()
        tx.with_context(payment_safe_write=True)._post_process()
        invoice.invalidate_recordset()
        event.invalidate_recordset()
        self.assertIn(invoice.payment_state, ("in_payment", "paid"))
        self.assertEqual(event.appointment_status, "booked")
        self.assertEqual(event.appointment_payment_status, "paid")
        # Paid booking cannot be cancelled online any more.
        cancel = self.url_open(
            f"/calendar/{event.access_token}/cancel", data={"csrf_token": csrf},
            allow_redirects=False,
        )
        self.assertEqual(cancel.status_code, 303)
        self.assertIn("state=paid_locked", cancel.headers.get("Location", ""))
        event.invalidate_recordset()
        self.assertEqual(event.appointment_status, "booked")
        self.assertTrue(event.active)
        confirmation = self.url_open(
            f"/calendar/view/{event.access_token}?state=paid_locked"
        )
        self.assertEqual(confirmation.status_code, 200)
        self.assertIn("Paid booking", confirmation.text)
        self.assertIn("Confirmed!", confirmation.text)
