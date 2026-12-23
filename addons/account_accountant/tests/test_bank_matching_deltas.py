# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command, fields
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBankMatchingDeltas(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.bank_journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.company.id)], limit=1
        )
        self.sale_journal = self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.company.id)], limit=1
        )
        self.partner_a = self.env["res.partner"].create({"name": "Delta Partner A"})
        self.partner_b = self.env["res.partner"].create({"name": "Delta Partner B"})
        self.receivable = self.env["account.account"].search(
            [("account_type", "=", "asset_receivable"), ("company_ids", "in", [self.company.id])],
            limit=1,
        )
        self.income = self.env["account.account"].search(
            [("account_type", "=", "income"), ("company_ids", "in", [self.company.id])],
            limit=1,
        )

    def _open_invoice(self, partner, amount, ref):
        inv = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": self.sale_journal.id,
                "partner_id": partner.id,
                "invoice_date": fields.Date.context_today(self),
                "ref": ref,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": ref,
                            "account_id": self.income.id,
                            "quantity": 1.0,
                            "price_unit": amount,
                        }
                    )
                ],
            }
        )
        inv.action_post()
        return inv

    def _statement_line(self, amount, ref, partner=None):
        return self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "date": fields.Date.context_today(self),
                "payment_ref": ref,
                "amount": amount,
                "partner_id": partner.id if partner else False,
            }
        )

    def test_d5_auto_match_candidate_selection_with_and_without_partner(self):
        self._open_invoice(self.partner_a, 100.0, "SHAREDWORD")
        line = self._statement_line(100.0, "Payment SHAREDWORD")
        line._try_auto_reconcile_statement_lines()
        self.assertTrue(line.is_reconciled)
        # Two candidates without partner: no match
        inv_b = self._open_invoice(self.partner_b, 200.0, "DUPLICATEWORD")
        inv_c = self._open_invoice(self.partner_a, 200.0, "DUPLICATEWORD")
        line2 = self._statement_line(200.0, "Payment DUPLICATEWORD")
        line2._try_auto_reconcile_statement_lines()
        self.assertFalse(line2.is_reconciled)
        # With partner and exactly one of several belonging to partner -> match
        line3 = self._statement_line(200.0, "Payment DUPLICATEWORD", partner=self.partner_b)
        line3._try_auto_reconcile_statement_lines()
        self.assertTrue(line3.is_reconciled)
        self.assertTrue(inv_b.exists() and inv_c.exists())

    def test_d7_overlapping_reference_words_ignored(self):
        self._open_invoice(self.partner_a, 300.0, "INVOICE")
        line = self._statement_line(300.0, "Payment INVOICE INV")
        self.assertFalse(line._match_accounts_query(line))

    def test_d8_partner_propagation_after_full_reconciliation(self):
        inv = self._open_invoice(self.partner_a, 400.0, "PROPAGATE")
        line = self._statement_line(400.0, "Payment PROPAGATE", partner=self.partner_a)
        payable = inv.line_ids.filtered(
            lambda aml: aml.account_id.account_type == "asset_receivable"
        )
        line.set_line_bank_statement_line(payable.ids)
        self.assertTrue(line.is_reconciled)
        liq, _susp, _others = line._seek_for_lines()
        self.assertEqual(liq.partner_id, self.partner_a)

    def test_d10_partner_lookup_from_account_number_company_scoped(self):
        other_company = self.env["res.company"].create({"name": "Other Delta Co"})
        other_partner = self.env["res.partner"].create(
            {"name": "Other Co Partner", "company_id": other_company.id}
        )
        self.env["res.partner.bank"].create(
            {
                "partner_id": other_partner.id,
                "account_number": "DE89370400440532013000",
                "company_id": other_company.id,
            }
        )
        line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "payment_ref": "Bank acc",
                "amount": 10.0,
                "account_number": "DE89370400440532013000",
            }
        )
        self.assertFalse(line._retrieve_partner())
        # Partner with no company is found
        unset_partner = self.env["res.partner"].create({"name": "No Company Partner"})
        self.env["res.partner.bank"].create(
            {
                "partner_id": unset_partner.id,
                "account_number": "FR1420041010050500013M02606",
            }
        )
        line2 = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "payment_ref": "Bank acc 2",
                "amount": 10.0,
                "account_number": "FR1420041010050500013M02606",
            }
        )
        self.assertEqual(line2._retrieve_partner(), unset_partner)

    def test_d11_bank_account_cleanup(self):
        partner = self.env["res.partner"].create({"name": "Cleanup Partner"})
        bank = self.env["res.partner.bank"].create(
            {"partner_id": partner.id, "account_number": "TR330006100519786457841326"}
        )
        line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "payment_ref": "Cleanup line",
                "amount": 12.0,
                "partner_id": partner.id,
                "account_number": "TR330006100519786457841326",
            }
        )
        line._unlink_unused_bank_account()
        self.assertFalse(bank.exists())
        # Kept when referenced by a payment
        bank2 = self.env["res.partner.bank"].create(
            {"partner_id": partner.id, "account_number": "TR490006100519786457841326"}
        )
        pay = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": partner.id,
                "amount": 12.0,
                "journal_id": self.bank_journal.id,
                "payment_method_line_id": self.bank_journal.inbound_payment_method_line_ids[:1].id,
                "partner_bank_id": bank2.id,
            }
        )
        line2 = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "payment_ref": "Cleanup line 2",
                "amount": 12.0,
                "partner_id": partner.id,
                "account_number": "TR490006100519786457841326",
            }
        )
        line2._unlink_unused_bank_account()
        self.assertTrue(bank2.exists())
        self.assertTrue(pay.exists())

    def test_d17_empty_journal_auto_reconcile_action(self):
        action = self.env["account.journal"].action_open_auto_reconcile_wizard()
        self.assertEqual(action["res_model"], "bank.rec.auto.reconcile.wizard")
        self.assertNotIn("default_journal_id", action["context"])

    def test_d17_fiscal_year_cache_invalidation(self):
        fy_model = self.env["account.fiscal.year"]
        fy_model.create(
            {
                "name": "FY Delta",
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 12, 31),
                "company_id": self.company.id,
            }
        )
        self.assertNotIn("res_currency_to_company_rates", self.env.cr.cache)

    def test_d13_suspense_line_is_flagged(self):
        line = self._statement_line(50.0, "Suspense flagged")
        _liq, susp, _others = line._seek_for_lines()
        self.assertTrue(susp)
        self.assertTrue(all(s.is_suspense_line for s in susp))

    def test_d12_edit_line_delete_action_and_suspense_guard(self):
        inv = self._open_invoice(self.partner_a, 150.0, "DELETEACTION")
        line = self._statement_line(150.0, "Payment DELETEACTION", partner=self.partner_a)
        payable = inv.line_ids.filtered(
            lambda aml: aml.account_id.account_type == "asset_receivable"
        )
        line.set_line_bank_statement_line(payable.ids)
        self.assertTrue(line.is_reconciled)
        _liq, _susp, others = line._seek_for_lines()
        self.assertTrue(others)
        action = others.action_delete_reconciled_line()
        self.assertEqual(action["res_model"], "account.bank.statement.line")
        self.assertEqual(action["context"].get("default_journal_id"), self.bank_journal.id)
        self.assertFalse(line.is_reconciled)

    def test_d6_matching_rule_partner_scope_order_and_tolerance(self):
        inv_old = self._open_invoice(self.partner_a, 100.0, "ORDERWORD")
        inv_new = self._open_invoice(self.partner_a, 100.0, "ORDERWORD")
        inv_b = self._open_invoice(self.partner_b, 100.0, "ORDERWORD")
        model = self.env["account.reconcile.model"].create(
            {
                "name": "Order Rule",
                "rule_type": "matching_rule",
                "trigger": "auto_reconcile",
                "matching_order": "old_first",
                "payment_tolerance": 0.0,
                "match_label": "contains",
                "match_label_param": "ORDERWORD",
            }
        )
        line = self._statement_line(100.0, "Payment ORDERWORD", partner=self.partner_a)
        self.assertTrue(model._apply_matching_rule(line))
        self.assertTrue(line.is_reconciled)
        # oldest-first picks the earlier item of partner_a
        def receivable_lines(inv):
            return inv.line_ids.filtered(
                lambda aml: aml.account_id.account_type == "asset_receivable"
            )

        self.assertTrue(all(receivable_lines(inv_old).mapped("reconciled")))
        self.assertFalse(any(receivable_lines(inv_new).mapped("reconciled")))
        self.assertFalse(any(receivable_lines(inv_b).mapped("reconciled")))
        # No partner: only unique candidate accepted
        model2 = self.env["account.reconcile.model"].create(
            {
                "name": "Order Rule Unique",
                "rule_type": "matching_rule",
                "trigger": "auto_reconcile",
                "match_label": "contains",
                "match_label_param": "UNIQUEWORD",
            }
        )
        self._open_invoice(self.partner_a, 50.0, "UNIQUEWORD")
        line2 = self._statement_line(50.0, "Payment UNIQUEWORD")
        self.assertTrue(model2._apply_matching_rule(line2))
        self.assertTrue(line2.is_reconciled)
        self._open_invoice(self.partner_a, 60.0, "AMBIGWORD")
        self._open_invoice(self.partner_b, 60.0, "AMBIGWORD")
        model3 = self.env["account.reconcile.model"].create(
            {
                "name": "Order Rule Ambiguous",
                "rule_type": "matching_rule",
                "trigger": "auto_reconcile",
                "match_label": "contains",
                "match_label_param": "AMBIGWORD",
            }
        )
        line3 = self._statement_line(60.0, "Payment AMBIGWORD")
        self.assertFalse(model3._apply_matching_rule(line3))
        self.assertFalse(line3.is_reconciled)

    def test_d13_editing_line_with_tax_recomputes_tax(self):
        tax = self.env["account.tax"].search(
            [("company_id", "=", self.company.id), ("type_tax_use", "=", "sale")], limit=1
        )
        if not tax:
            self.skipTest("No sale tax available")
        line = self._statement_line(120.0, "Tax edit line")
        line.set_account_bank_statement_line(self.income.id, tax_ids=[tax.id], label="Tax edit")
        _liq, _susp, others = line._seek_for_lines()
        base_line = others.filtered(lambda aml: not aml.tax_repartition_line_id)[:1]
        self.assertTrue(base_line)
        base_line.with_context(bank_rec_edit_line=True).write({"balance": -100.0})
        self.assertAlmostEqual(base_line.balance, -100.0)
        tax_lines = line.move_id.line_ids.filtered("tax_repartition_line_id")
        self.assertTrue(tax_lines)
        expected = abs(100.0 * tax.amount / 100.0)
        self.assertAlmostEqual(abs(sum(tax_lines.mapped("balance"))), expected, places=2)

    def test_d16_predictive_name_follows_label_and_keeps_product(self):
        product = self.env["product.product"].create(
            {"name": "Predicted Service", "type": "service", "purchase_ok": True}
        )
        line = self.env["account.move.line"].new(
            {
                "display_type": "product",
                "product_id": product.id,
                "label": "Predicted Service\nSpecial label line",
                "account_id": self.income.id,
            }
        )
        line._onchange_name_predictive()
        self.assertEqual(line.name, "Special label line")
        self.assertEqual(line.product_id, product)
        self.assertEqual(line.account_id, self.income)

    def test_d16_predictive_product_account_tax_from_history(self):
        purchase_journal = self.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", self.company.id)], limit=1
        )
        purchase_tax = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company.id),
                ("type_tax_use", "=", "purchase"),
            ],
            limit=1,
        )
        self.assertTrue(purchase_journal and purchase_tax)
        product = self.env["product.product"].create(
            {
                "name": "History Product",
                "type": "service",
                "purchase_ok": True,
                "supplier_taxes_id": [Command.set(purchase_tax.ids)],
            }
        )
        expense_account = self.env["account.account"].search(
            [
                ("account_type", "=", "expense"),
                ("company_ids", "in", [self.company.id]),
            ],
            limit=1,
        )
        self.assertTrue(expense_account)
        prior = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "journal_id": purchase_journal.id,
                "partner_id": self.partner_a.id,
                "invoice_date": fields.Date.context_today(self.env.user),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "name": "History label",
                            "account_id": expense_account.id,
                            "quantity": 1.0,
                            "price_unit": 42.0,
                            "tax_ids": [Command.set(purchase_tax.ids)],
                        }
                    )
                ],
            }
        )
        prior.action_post()
        # A draft bill on the same partner and label predicts product/account/tax/price.
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "journal_id": purchase_journal.id,
                "partner_id": self.partner_a.id,
                "invoice_date": fields.Date.context_today(self.env.user),
            }
        )
        new_line = self.env["account.move.line"].new(
            {
                "move_id": bill.id,
                "display_type": "product",
                "partner_id": self.partner_a.id,
                "account_id": self.income.id,
                "label": "History label",
                "quantity": 1.0,
                "price_unit": 1.0,
            }
        )
        new_line._onchange_name_predictive()
        self.assertEqual(new_line.name, "History label")
        self.assertEqual(new_line.product_id, product)
        self.assertEqual(new_line.account_id, expense_account)
        self.assertEqual(new_line.tax_ids.ids, purchase_tax.ids)
        self.assertAlmostEqual(new_line.price_unit, 42.0)
        # With a product already selected, product/account/taxes are kept.
        existing = self.env["account.move.line"].new(
            {
                "move_id": bill.id,
                "display_type": "product",
                "partner_id": self.partner_a.id,
                "product_id": product.id,
                "account_id": self.income.id,
                "tax_ids": [Command.clear()],
                "label": "History Product\nDetail line",
                "quantity": 1.0,
                "price_unit": 7.0,
            }
        )
        existing._onchange_name_predictive()
        self.assertEqual(existing.product_id, product)
        self.assertEqual(existing.account_id, self.income)
        self.assertFalse(existing.tax_ids)
        self.assertEqual(existing.name, "Detail line")
        # Disabled prediction leaves the label untouched.
        new_line.name = "Existing"
        with self.env["account.move.line"].with_context(
            disable_onchange_name_predictive=["all"]
        ).env.cr.savepoint():
            new_line._onchange_name_predictive()
        self.assertEqual(new_line.name, "Existing")

    def test_d9_auto_created_rule_label_expansion(self):
        single = self.env["account.reconcile.model"].create(
            {
                "name": "Auto Single",
                "created_automatically": True,
                "trigger": "manual",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.income.id,
                            "amount_type": "percentage",
                            "amount_string": "100",
                            "label": "BANK FEE MARCH",
                        }
                    )
                ],
            }
        )
        line = self._statement_line(-20.0, "BANK FEE APRIL")
        line.set_account_bank_statement_line(self.income.id, label="BANK FEE APRIL")
        line._prepare_auto_reconcile_model(single)
        self.assertEqual(single.line_ids.label, "BANK FEE ")
        multi = self.env["account.reconcile.model"].create(
            {
                "name": "Auto Multi",
                "created_automatically": True,
                "trigger": "manual",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.income.id,
                            "amount_type": "percentage",
                            "amount_string": "50",
                            "label": "BANK FEE MARCH",
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.receivable.id,
                            "amount_type": "percentage",
                            "amount_string": "50",
                            "label": "BANK FEE MARCH",
                        }
                    ),
                ],
            }
        )
        line2 = self._statement_line(-20.0, "BANK FEE MAY")
        line2.set_account_bank_statement_line(self.income.id, label="BANK FEE MAY")
        line2._prepare_auto_reconcile_model(multi)
        self.assertEqual(multi.line_ids.mapped("label"), ["BANK FEE MARCH", "BANK FEE MARCH"])

    def test_d14_outstanding_widget_uses_saved_origin_and_statement_lines(self):
        self._statement_line(120.0, "Outstanding line", partner=self.partner_a)
        with Form(self.env["account.move"].with_context(default_move_type="out_invoice")) as form:
            with form.invoice_line_ids.new() as line_form:
                line_form.price_unit = 120.0
            form.partner_id = self.partner_a
            self.assertFalse(form.invoice_outstanding_credits_debits_widget)
        invoice = form.record
        widget = invoice.invoice_outstanding_credits_debits_widget
        self.assertTrue(widget)
        self.assertEqual(widget["move_id"], invoice.id)
        self.assertTrue(any(c.get("statement_line") for c in widget["content"]))
