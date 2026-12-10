# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from lxml import etree
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "post_install_l10n")
class TestTrNilveraEinvoiceSubscription(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tr = cls.env.ref("base.tr")
        cls.tr_company = cls.env["res.company"].create(
            {"name": "TR Sub Cloud A.S.", "country_id": tr.id}
        )
        cls.env["account.chart.template"].try_loading(
            "tr", company=cls.tr_company, install_demo=False
        )
        cls.customer = cls.env["res.partner"].create(
            {
                "country_id": tr.id,
                "email": "billing@musteri.test",
                "l10n_tr_nilvera_customer_status": "earchive",
                "name": "Musteri Teknoloji A.S.",
                "street": "Buyukdere Cad. 10",
                "city": "Istanbul",
                "vat": "1234567890",
            }
        )
        cls.sub_product = cls.env["product.product"].create(
            {
                "list_price": 1200.0,
                "name": "Cloud ERP Subscription",
                "recurring_invoice": True,
                "type": "service",
            }
        )
        cls.onetime_product = cls.env["product.product"].create(
            {
                "list_price": 300.0,
                "name": "Initial Setup Fee",
                "recurring_invoice": False,
                "type": "service",
            }
        )
        receivable = (
            cls.env["account.account"]
            .with_company(cls.tr_company)
            .search(
                [
                    ("account_type", "=", "asset_receivable"),
                    ("company_ids", "in", [cls.tr_company.id]),
                ],
                limit=1,
            )
        )
        if not receivable:
            receivable = (
                cls.env["account.account"]
                .with_company(cls.tr_company)
                .create(
                    {
                        "account_type": "asset_receivable",
                        "code": "120999",
                        "company_ids": [Command.set([cls.tr_company.id])],
                        "name": "Test Receivable",
                        "reconcile": True,
                    }
                )
            )
        cls.customer.with_company(cls.tr_company).property_account_receivable_id = receivable
        tax_group = (
            cls.env["account.tax.group"]
            .with_company(cls.tr_company)
            .create({"company_id": cls.tr_company.id, "country_id": tr.id, "name": "KDV"})
        )
        cls.vat_tax = (
            cls.env["account.tax"]
            .with_company(cls.tr_company)
            .create(
                {
                    "amount": 20.0,
                    "company_id": cls.tr_company.id,
                    "name": "KDV 20%",
                    "tax_group_id": tax_group.id,
                    "type_tax_use": "sale",
                }
            )
        )
        cls.journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.tr_company.id), ("type", "=", "sale")], limit=1
        )
        if not cls.journal:
            income = cls.env["account.account"].with_company(cls.tr_company).create(
                {
                    "account_type": "income",
                    "code": "600999",
                    "company_ids": [Command.set([cls.tr_company.id])],
                    "name": "Test Sales",
                }
            )
            cls.journal = cls.env["account.journal"].with_company(cls.tr_company).create(
                {
                    "code": "TSL",
                    "company_id": cls.tr_company.id,
                    "default_account_id": income.id,
                    "name": "TR Sales Test",
                    "type": "sale",
                }
            )
        cls.income_account = cls.journal.default_account_id or cls.env[
            "account.account"
        ].with_company(cls.tr_company).search(
            [
                ("account_type", "=", "income"),
                ("company_ids", "in", [cls.tr_company.id]),
            ],
            limit=1,
        )

    def _make_invoice(self, lines_vals, name="INV/2026/00001"):
        prepared = []
        for vals in lines_vals:
            row = dict(vals)
            if row.get("display_type") in (None, "product") and "account_id" not in row:
                row["account_id"] = self.income_account.id
            if row.get("display_type") in (None, "product") and "tax_ids" not in row:
                row["tax_ids"] = [Command.set([self.vat_tax.id])]
            prepared.append(Command.create(row))
        return (
            self.env["account.move"]
            .with_company(self.tr_company)
            .create(
                {
                    "company_id": self.tr_company.id,
                    "invoice_date": date(2026, 1, 1),
                    "invoice_line_ids": prepared,
                    "journal_id": self.journal.id,
                    "move_type": "out_invoice",
                    "name": name,
                    "partner_id": self.customer.id,
                }
            )
        )

    def test_a01_module_auto_install(self):
        mod = (
            self.env["ir.module.module"]
            .sudo()
            ._get("l10n_tr_nilvera_einvoice_subscription_sale")
        )
        self.assertEqual(mod.state, "installed")
        self.assertTrue(mod.auto_install)

    def test_a12_ubl_invoice_period_and_sale_line_dates(self):
        plan = self.env["sale.subscription.plan"].create(
            {
                "billing_period_unit": "month",
                "billing_period_value": 1,
                "name": "Monthly TR",
            }
        )
        order = (
            self.env["sale.order"]
            .with_company(self.tr_company)
            .create(
                {
                    "company_id": self.tr_company.id,
                    "next_invoice_date": date(2026, 1, 1),
                    "order_line": [
                        Command.create(
                            {"product_id": self.sub_product.id, "product_uom_qty": 1.0}
                        )
                    ],
                    "partner_id": self.customer.id,
                    "plan_id": plan.id,
                    "start_date": date(2026, 1, 1),
                }
            )
        )
        line_vals = order.order_line._prepare_invoice_line()
        self.assertEqual(line_vals["deferred_start_date"], date(2026, 1, 1))
        self.assertEqual(line_vals["deferred_end_date"], date(2026, 1, 31))

        inv = self._make_invoice(
            [
                {
                    "name": "Setup",
                    "price_unit": 300.0,
                    "product_id": self.onetime_product.id,
                    "sequence": 1,
                },
                {
                    "deferred_end_date": date(2026, 3, 31),
                    "deferred_start_date": date(2026, 3, 1),
                    "name": "March Sub",
                    "price_unit": 1200.0,
                    "product_id": self.sub_product.id,
                    "sequence": 20,
                },
                {
                    "deferred_end_date": date(2026, 2, 28),
                    "deferred_start_date": date(2026, 2, 1),
                    "name": "February Sub",
                    "price_unit": 1200.0,
                    "product_id": self.sub_product.id,
                    "sequence": 10,
                },
            ]
        )
        ubl = self.env["account.edi.xml.ubl.tr"]
        xml_bytes, _errors = ubl._export_invoice(inv)
        root = etree.fromstring(xml_bytes)
        ns = {k: v for k, v in root.nsmap.items() if k}
        self.assertEqual(
            root.findtext("cac:InvoicePeriod/cbc:StartDate", namespaces=ns), "2026-02-01"
        )
        self.assertEqual(
            root.findtext("cac:InvoicePeriod/cbc:EndDate", namespaces=ns), "2026-02-28"
        )

        # No complete recurring period -> cac:InvoicePeriod omitted
        inv_plain = self._make_invoice(
            [
                {
                    "deferred_start_date": date(2026, 1, 1),
                    "name": "Incomplete Sub",
                    "price_unit": 1200.0,
                    "product_id": self.sub_product.id,
                }
            ],
            name="INV/2026/00002",
        )
        plain_bytes, _errors = ubl._export_invoice(inv_plain)
        plain_root = etree.fromstring(plain_bytes)
        plain_ns = {k: v for k, v in plain_root.nsmap.items() if k}
        self.assertIsNone(plain_root.find("cac:InvoicePeriod", namespaces=plain_ns))

    def test_a13_send_and_print_subscription_date_alert(self):
        sender = self.env["account.move.send"].with_company(self.tr_company)
        inv_ok = self._make_invoice(
            [
                {
                    "deferred_end_date": date(2026, 1, 31),
                    "deferred_start_date": date(2026, 1, 1),
                    "price_unit": 1000.0,
                    "product_id": self.sub_product.id,
                },
                {
                    "deferred_end_date": date(2026, 1, 31),
                    "deferred_start_date": date(2026, 1, 1),
                    "price_unit": 500.0,
                    "product_id": self.sub_product.id,
                },
                {"price_unit": 200.0, "product_id": self.onetime_product.id},
            ],
            name="INV/2026/00010",
        )
        ok_settings = {
            **sender._get_default_sending_settings(inv_ok),
            "mail_partner_ids": self.customer,
        }
        ok_alerts = sender._get_alerts(inv_ok, {inv_ok: ok_settings})
        self.assertNotIn("tr_invalid_subscription_dates", ok_alerts)

        inv_bad = self._make_invoice(
            [
                {
                    "deferred_end_date": date(2026, 1, 31),
                    "deferred_start_date": date(2026, 1, 1),
                    "price_unit": 1000.0,
                    "product_id": self.sub_product.id,
                },
                {
                    "deferred_end_date": date(2026, 2, 28),
                    "deferred_start_date": date(2026, 1, 1),
                    "price_unit": 1000.0,
                    "product_id": self.sub_product.id,
                },
            ],
            name="INV/2026/00011",
        )
        bad_settings = {
            **sender._get_default_sending_settings(inv_bad),
            "mail_partner_ids": self.customer,
        }
        bad_alerts = sender._get_alerts(inv_bad, {inv_bad: bad_settings})
        self.assertIn("tr_invalid_subscription_dates", bad_alerts)
        alert = bad_alerts["tr_invalid_subscription_dates"]
        self.assertEqual(alert["level"], "danger")
        self.assertEqual(alert["action_text"], "View Invoice(s)")
        self.assertEqual(alert["action"].get("res_id"), inv_bad.id)
