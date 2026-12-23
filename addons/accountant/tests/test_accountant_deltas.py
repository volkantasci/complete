# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountantMenuDeltas(TransactionCase):
    def test_d4_reporting_and_dashboard_menus_restricted_to_readonly(self):
        readonly = self.env.ref("account.group_account_readonly")
        basic = self.env.ref("account.group_account_basic")
        menu_ids = [
            "accountant.menu_action_account_report_balance_sheet",
            "accountant.menu_action_account_report_profit_and_loss",
            "accountant.menu_action_account_report_cash_flow",
            "accountant.account_reports_audit_menu",
            "accountant.menu_action_account_report_coa",
            "accountant.menu_action_account_report_general_ledger",
            "accountant.menu_action_account_report_gt",
            "accountant.menu_action_account_report_exec_summary",
            "account.menu_board_journal_1",
            "account_reports.menu_action_account_report_sales",
        ]
        for xmlid in menu_ids:
            menu = self.env.ref(xmlid)
            self.assertIn(
                readonly,
                menu.group_ids,
                f"{xmlid} must be visible to read-only accountants",
            )
            self.assertNotIn(
                basic,
                menu.group_ids,
                f"{xmlid} must not grant the basic accounting group directly",
            )

    def test_d4_dashboard_balance_is_link_for_readonly_only(self):
        view = self.env.ref("account_accountant.account_journal_dashboard_kanban_view_bankrec")
        self.assertIn('name="action_open_bank_balance_in_gl"', view.arch)
        self.assertIn('groups="account.group_account_readonly">Balance</a>', view.arch)
        self.assertIn('groups="!account.group_account_readonly">Balance</span>', view.arch)
