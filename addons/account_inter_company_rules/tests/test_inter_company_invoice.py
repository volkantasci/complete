# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
from datetime import date

from odoo.tests import TransactionCase, tagged
from pypdf import PdfWriter


@tagged("post_install", "-at_install")
class TestInterCompanyInvoice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True
        cls.co_seller = cls.env["res.company"].create(
            {
                "name": "IC Seller BV",
                "currency_id": cls.eur.id,
                "country_id": cls.env.ref("base.be").id,
            }
        )
        cls.co_buyer = cls.env["res.company"].create(
            {
                "name": "IC Buyer GmbH",
                "currency_id": cls.eur.id,
                "country_id": cls.env.ref("base.de").id,
            }
        )
        cls.env.user.company_ids = [(4, cls.co_seller.id), (4, cls.co_buyer.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.co_seller, install_demo=False
        )
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.co_buyer, install_demo=False
        )
        cls.sale_journal = (
            cls.env["account.journal"]
            .with_company(cls.co_seller)
            .search([("type", "=", "sale"), ("company_id", "=", cls.co_seller.id)], limit=1)
        )
        cls.purchase_journal = (
            cls.env["account.journal"]
            .with_company(cls.co_buyer)
            .search([("type", "=", "purchase"), ("company_id", "=", cls.co_buyer.id)], limit=1)
        )
        cls.co_buyer.write(
            {
                "intercompany_generate_bills_refund": True,
                "intercompany_document_state": "draft",
                "intercompany_purchase_journal_id": cls.purchase_journal.id,
            }
        )

    def _create_seller_move(self, move_type="out_invoice", line_vals=None):
        lines = line_vals or [
            {"name": "Inter-Company Consulting", "quantity": 2.0, "price_unit": 450.0}
        ]
        return (
            self.env["account.move"]
            .with_company(self.co_seller)
            .create(
                {
                    "move_type": move_type,
                    "company_id": self.co_seller.id,
                    "journal_id": self.sale_journal.id,
                    "partner_id": self.co_buyer.partner_id.id,
                    "currency_id": self.eur.id,
                    "invoice_date": date(2026, 11, 15),
                    "invoice_line_ids": [(0, 0, vals) for vals in lines],
                }
            )
        )

    def test_01_draft_mirror_bill_and_no_loop(self):
        inv = self._create_seller_move("out_invoice")
        inv.action_post()
        mirror = (
            self.env["account.move"]
            .sudo()
            .search([("auto_invoice_id", "=", inv.id), ("company_id", "=", self.co_buyer.id)])
        )
        self.assertEqual(len(mirror), 1)
        self.assertEqual(mirror.move_type, "in_invoice")
        self.assertEqual(mirror.state, "draft")
        self.assertTrue(mirror.auto_generated)
        self.assertEqual(mirror.journal_id, self.purchase_journal)
        self.assertAlmostEqual(mirror.amount_untaxed, 900.0, places=2)
        mirror.with_company(self.co_buyer).action_post()
        self.assertFalse(
            self.env["account.move"].sudo().search([("auto_invoice_id", "=", mirror.id)])
        )

    def test_02_posted_mode_and_credit_note(self):
        self.co_buyer.intercompany_document_state = "posted"
        refund = self._create_seller_move("out_refund")
        refund.action_post()
        mirror = (
            self.env["account.move"]
            .sudo()
            .search([("auto_invoice_id", "=", refund.id), ("company_id", "=", self.co_buyer.id)])
        )
        self.assertEqual(len(mirror), 1)
        self.assertEqual(mirror.move_type, "in_refund")
        self.assertEqual(mirror.state, "posted")

    def test_03_single_company_product_and_portable_analytic(self):
        self.co_buyer.intercompany_document_state = "draft"
        private_prod = self.env["product.product"].create(
            {"name": "Seller Only SKU", "company_id": self.co_seller.id}
        )
        shared_prod = self.env["product.product"].create(
            {"name": "Shared Group SKU", "company_id": False}
        )
        plan = self.env["account.analytic.plan"].create({"name": "IC Group Plan"})
        portable_acc = self.env["account.analytic.account"].create(
            {"name": "Portable Cost Center", "plan_id": plan.id, "company_id": False}
        )
        inv = self._create_seller_move(
            "out_invoice",
            line_vals=[
                {
                    "name": "Seller Only SKU",
                    "product_id": private_prod.id,
                    "quantity": 1.0,
                    "price_unit": 300.0,
                    "analytic_distribution": {str(portable_acc.id): 100.0},
                },
                {
                    "name": "Shared Group SKU",
                    "product_id": shared_prod.id,
                    "quantity": 1.0,
                    "price_unit": 200.0,
                },
            ],
        )
        inv.action_post()
        mirror = (
            self.env["account.move"]
            .sudo()
            .search([("auto_invoice_id", "=", inv.id), ("company_id", "=", self.co_buyer.id)])
        )
        self.assertEqual(len(mirror.invoice_line_ids), 2)
        ln_priv = mirror.invoice_line_ids.filtered(lambda ln: ln.name == "Seller Only SKU")
        ln_shared = mirror.invoice_line_ids.filtered(lambda ln: ln.name == "Shared Group SKU")
        self.assertFalse(ln_priv.product_id)
        self.assertAlmostEqual(ln_priv.price_unit, 300.0, places=2)
        self.assertEqual(ln_priv.analytic_distribution, {str(portable_acc.id): 100.0})
        self.assertEqual(ln_shared.product_id, shared_prod)

    def test_04_pdf_attachment_mirroring(self):
        self.co_buyer.intercompany_document_state = "draft"
        inv = self._create_seller_move("out_invoice")
        inv.action_post()
        mirror = (
            self.env["account.move"]
            .sudo()
            .search([("auto_invoice_id", "=", inv.id), ("company_id", "=", self.co_buyer.id)])
        )
        writer = PdfWriter()
        writer.add_blank_page(200, 200)
        buf = io.BytesIO()
        writer.write(buf)
        minimal_pdf = buf.getvalue()
        pdf_att = self.env["ir.attachment"].sudo().create(
            {
                "name": "source_invoice.pdf",
                "type": "binary",
                "raw": minimal_pdf,
                "res_model": "account.move",
                "res_id": inv.id,
                "mimetype": "application/pdf",
            }
        )
        inv.sudo().write({"message_main_attachment_id": pdf_att.id})
        self.env["account.move.send"]._inter_company_mirror_invoice_pdfs(inv)
        mirror.invalidate_recordset(["message_main_attachment_id"])
        self.assertTrue(mirror.message_main_attachment_id)
        self.assertEqual(mirror.message_main_attachment_id.mimetype, "application/pdf")
        self.assertTrue(mirror.message_main_attachment_id.name.endswith(".pdf"))

    def _search_mirror(self, move):
        return (
            self.env["account.move"]
            .sudo()
            .search(
                [("auto_invoice_id", "=", move.id), ("company_id", "=", self.co_buyer.id)]
            )
        )

    def test_05_header_fields_and_default_analytic_distribution(self):
        self.co_buyer.intercompany_document_state = "draft"
        shared_term = self.env["account.payment.term"].create(
            {"name": "IC Shared Term", "company_id": False}
        )
        private_term = self.env["account.payment.term"].create(
            {"name": "Seller Private Term", "company_id": self.co_seller.id}
        )
        # Private payment terms of the source company must not be copied.
        inv_private = self._create_seller_move("out_invoice")
        inv_private.write(
            {
                "invoice_payment_term_id": private_term.id,
                "payment_reference": "IC-REF-001",
            }
        )
        inv_private.action_post()
        mirror_private = self._search_mirror(inv_private)
        self.assertEqual(len(mirror_private), 1)
        self.assertEqual(mirror_private.payment_reference, "IC-REF-001")
        self.assertIn(self.co_seller.display_name, mirror_private.invoice_origin)
        self.assertIn(inv_private.name, mirror_private.invoice_origin)
        self.assertFalse(mirror_private.invoice_payment_term_id)
        # Shared (company-independent) payment terms are copied.
        inv_shared = self._create_seller_move("out_invoice")
        inv_shared.write({"invoice_payment_term_id": shared_term.id})
        inv_shared.action_post()
        mirror_shared = self._search_mirror(inv_shared)
        self.assertEqual(mirror_shared.invoice_payment_term_id, shared_term)
        # Analytic distribution: buyer default + shared accounts kept, seller
        # private accounts stripped.
        plan = self.env["account.analytic.plan"].create({"name": "IC Distribution Plan"})
        buyer_acc = self.env["account.analytic.account"].create(
            {"name": "Buyer Default AA", "plan_id": plan.id, "company_id": self.co_buyer.id}
        )
        shared_acc = self.env["account.analytic.account"].create(
            {"name": "Shared AA", "plan_id": plan.id, "company_id": False}
        )
        seller_acc = self.env["account.analytic.account"].create(
            {
                "name": "Seller Private AA",
                "plan_id": plan.id,
                "company_id": self.co_seller.id,
            }
        )
        self.env["account.analytic.distribution.model"].with_company(self.co_buyer).create(
            {
                "partner_id": self.co_seller.partner_id.id,
                "company_id": self.co_buyer.id,
                "analytic_distribution": {str(buyer_acc.id): 100.0},
            }
        )
        inv_analytic = self._create_seller_move(
            "out_invoice",
            line_vals=[
                {
                    "name": "Analytic Consulting",
                    "quantity": 1.0,
                    "price_unit": 500.0,
                    "analytic_distribution": {
                        str(shared_acc.id): 60.0,
                        str(seller_acc.id): 40.0,
                    },
                }
            ],
        )
        inv_analytic.action_post()
        mirror_analytic = self._search_mirror(inv_analytic)
        self.assertEqual(len(mirror_analytic), 1)
        mirror_line = mirror_analytic.invoice_line_ids.filtered(
            lambda ln: ln.name == "Analytic Consulting"
        )
        self.assertEqual(len(mirror_line), 1)
        distribution = mirror_line.analytic_distribution or {}
        self.assertEqual(distribution.get(str(buyer_acc.id)), 100.0)
        self.assertIn(str(shared_acc.id), distribution)
        self.assertNotIn(str(seller_acc.id), distribution)
