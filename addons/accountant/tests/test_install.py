# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountantApp(TransactionCase):
    """Verify accountant replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "accountant")], limit=1
        )
        self.assertTrue(module, "Module record accountant must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_bundled_dependencies_and_models_are_active(self):
        expected_deps = [
            "account",
            "account_usability",
            "account_financial_report",
            "account_reconcile_oca",
            "account_asset_management",
            "account_fiscal_year",
            "account_fiscal_year_closing",
            "account_lock_date_update",
            "account_journal_lock_date",
            "account_move_template",
            "account_payment_order",
            "account_credit_control",
            "account_tax_balance",
            "account_statement_import_file",
            "account_statement_import_camt",
            "account_statement_import_sheet_file",
            "currency_rate_update",
            "mis_builder",
            "mis_builder_budget",
            "partner_statement",
            "complete_account_ocr",
        ]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "account.move",
            "account.asset",
            "account.fiscalyear.closing",
            "account.payment.order",
            "mis.report",
            "mis.budget",
            "complete.ocr.job",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
