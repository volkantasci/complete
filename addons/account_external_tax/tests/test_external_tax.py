# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.account.controllers.portal import PortalAccount
from odoo.addons.account_external_tax.controllers.portal import CustomerPortalExternalTax
from odoo.tests.common import TransactionCase


class TestAccountExternalTax(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "External Tax Customer"})
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "External Zero Tax",
                "amount": 0.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": cls.env.company.id,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "External Tax Service",
                "list_price": 100.0,
                "standard_price": 50.0,
                "taxes_id": [Command.set([cls.tax.id])],
            }
        )

    @contextmanager
    def _external_tax_enabled(self, calls, payload=None, summary="External tax result"):
        account_move_class = type(self.env["account.move"])

        def compute(records):
            for record in records:
                record.is_tax_computed_externally = True

        def get_external_taxes(records):
            calls.append(records.ids)
            value = payload(records) if callable(payload) else payload
            return value or {}, summary

        with (
            patch.object(
                account_move_class,
                "_compute_is_tax_computed_externally",
                compute,
            ),
            patch.object(account_move_class, "_get_external_taxes", get_external_taxes),
        ):
            yield

    def _create_invoice(self):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
                "invoice_date": date(2026, 12, 21),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "name": "External Tax Service",
                            "quantity": 2.0,
                            "price_unit": 100.0,
                            "tax_ids": [Command.set([self.tax.id])],
                        }
                    )
                ],
            }
        )

    def test_zero_line_retained_and_button_applies_amount(self):
        calls = []
        with self._external_tax_enabled(calls, payload={self.tax.id: 25.0}):
            invoice = self._create_invoice()
            self.assertTrue(invoice.is_tax_computed_externally)
            tax_line = invoice.line_ids.filtered(lambda line: line.tax_line_id == self.tax)
            self.assertTrue(tax_line, "The zero amount tax line must be kept")
            self.assertAlmostEqual(tax_line.balance, 0.0, places=2)
            self.assertTrue(invoice.button_external_tax_calculation())
            self.assertEqual(len(calls), 1)
            tax_line.invalidate_recordset()
            self.assertAlmostEqual(tax_line.balance, -25.0, places=2)
            self.assertAlmostEqual(tax_line.amount_currency, -25.0, places=2)
            self.assertAlmostEqual(sum(invoice.line_ids.mapped("balance")), 0.0, places=2)
            self.assertAlmostEqual(invoice.amount_total, 225.0, places=2)

    def test_posting_refreshes_external_taxes(self):
        calls = []
        with self._external_tax_enabled(calls, payload={self.tax.id: 10.0}):
            invoice = self._create_invoice()
            calls.clear()
            invoice.action_post()
            self.assertEqual(invoice.state, "posted")
            self.assertTrue(calls)
            tax_line = invoice.line_ids.filtered(lambda line: line.tax_line_id == self.tax)
            self.assertAlmostEqual(tax_line.balance, -10.0, places=2)
            self.assertAlmostEqual(invoice.amount_total, 210.0, places=2)

    def test_payment_link_wizard_refreshes_external_taxes(self):
        calls = []
        with self._external_tax_enabled(calls, payload={self.tax.id: 5.0}):
            invoice = self._create_invoice()
            calls.clear()
            self.env["payment.link.wizard"].with_context(
                active_model="account.move", active_id=invoice.id
            ).default_get(["amount"])
            self.assertTrue(calls)

    def test_portal_detail_refreshes_external_taxes(self):
        calls = []
        with self._external_tax_enabled(calls, payload={self.tax.id: 7.0}):
            invoice = self._create_invoice()
            calls.clear()
            controller = CustomerPortalExternalTax()
            with (
                patch.object(
                    controller,
                    "_document_check_access",
                    return_value=invoice.sudo(),
                ),
                patch.object(
                    PortalAccount,
                    "portal_my_invoice_detail",
                    return_value="ok",
                ),
            ):
                endpoint = (
                    CustomerPortalExternalTax.portal_my_invoice_detail.original_endpoint
                )
                result = endpoint(controller, invoice.id)
            self.assertEqual(result, "ok")
            self.assertTrue(calls)

    def test_line_data_and_date_helpers(self):
        calls = []
        with self._external_tax_enabled(calls, payload={}):
            invoice = self._create_invoice()
            lines = invoice._get_lines_eligible_for_external_taxes()
            self.assertEqual(len(lines), 1)
            data = invoice._get_line_data_for_external_taxes()
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["product_id"], self.product.id)
            self.assertAlmostEqual(data[0]["quantity"], 2.0, places=2)
            self.assertAlmostEqual(data[0]["price_unit"], 100.0, places=2)
            self.assertEqual(data[0]["tax_ids"], [self.tax.id])
            self.assertEqual(
                invoice._get_date_for_external_taxes(), fields.Date.to_date("2026-12-21")
            )
            self.assertIn(invoice, invoice._filtered_external_tax_moves())

    def test_view_contains_compute_taxes_button_and_hides_tax_mode(self):
        arch = self.env["account.move"].get_view(view_type="form")["arch"]
        self.assertIn("button_external_tax_calculation", arch)
        self.assertIn("Compute Taxes", arch)
        self.assertIn("is_tax_computed_externally", arch)

    def test_unlink_voids_external_taxes(self):
        calls = []
        with self._external_tax_enabled(calls, payload={}):
            invoice = self._create_invoice()
            invoice_id = invoice.id
            uncommitted = []
            account_move_class = type(self.env["account.move"])

            def uncommit(records):
                uncommitted.extend(records.ids)
                return True

            with patch.object(account_move_class, "_uncommit_external_taxes", uncommit):
                invoice.unlink()
            self.assertIn(invoice_id, uncommitted)
