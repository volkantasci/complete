# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand screenshots for the accounting-side bank matching surfaces."""
import base64
import json
import os
import pathlib
import unittest
from datetime import timedelta
from unittest import mock

import odoo
from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "R1041_SCREENS"
MARK = "R1041_SHOT "


@tagged("-standard", "account_accountant_screens", "post_install", "-at_install")
class TestAccountAccountantScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US"})
        cls.has_theme = bool(
            cls.env["ir.module.module"].search_count(
                [("name", "=", "web_enterprise"), ("state", "=", "installed")]
            )
        )
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        company = cls.company
        journal = env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )
        sale_journal = env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", company.id)], limit=1
        )
        income = env["account.account"].search(
            [
                ("account_type", "=", "income"),
                ("company_ids", "in", [company.id]),
            ],
            limit=1,
        )
        expense = env["account.account"].search(
            [
                ("account_type", "=", "expense"),
                ("company_ids", "in", [company.id]),
            ],
            limit=1,
        )
        today = fields.Date.context_today(cls.admin)
        customer = env["res.partner"].create({"name": "Lumina Design"})
        cls.customer = customer
        cls.bank_journal = journal

        # A reconciled customer invoice matched by a statement line.
        invoice = env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": sale_journal.id,
                "partner_id": customer.id,
                "invoice_date": today - timedelta(days=5),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Brand identity package",
                            "account_id": income.id,
                            "quantity": 1,
                            "price_unit": 738.75,
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        receivable = invoice.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        matched = env["account.bank.statement.line"].create(
            {
                "journal_id": journal.id,
                "date": today - timedelta(days=1),
                "payment_ref": "Lumina Design INV/2026/00008",
                "amount": 738.75,
                "partner_id": customer.id,
            }
        )
        matched.set_line_bank_statement_line(receivable.ids)
        cls.matched_line = matched
        cls.normal_card_id = matched.id
        normal_others = matched._seek_for_lines()[2]
        cls.normal_line_id = normal_others[0].id if normal_others else matched.id

        # A reconciled expense line and an unreconciled suspense line.
        rent = env["account.bank.statement.line"].create(
            {
                "journal_id": journal.id,
                "date": today - timedelta(days=2),
                "payment_ref": "Office rent November",
                "amount": -850.0,
            }
        )
        rent.set_account_bank_statement_line(expense.id, label="Office rent")
        cls.rent_line = rent

        suspense = env["account.bank.statement.line"].create(
            {
                "journal_id": journal.id,
                "date": today,
                "payment_ref": "R:9772938 10/07 AX 9415116318 T:5 BRT: 100.00",
                "amount": 96.67,
            }
        )
        cls.suspense_card_id = suspense.id
        susp = suspense._seek_for_lines()[1]
        cls.suspense_line_id = susp[0].id if susp else suspense.id

        # Open customer invoice + matching statement line for the Reconcile N state.
        open_invoice = env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": sale_journal.id,
                "partner_id": customer.id,
                "invoice_date": today - timedelta(days=10),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Retainer",
                            "account_id": income.id,
                            "quantity": 1,
                            "price_unit": 2000.0,
                        }
                    )
                ],
            }
        )
        open_invoice.action_post()
        env["account.bank.statement.line"].create(
            {
                "journal_id": journal.id,
                "date": today - timedelta(days=3),
                "payment_ref": "Oakline Interiors Retainer Transfer",
                "amount": 2000.0,
                "partner_id": customer.id,
            }
        )
        env["account.bank.statement.line"].create(
            {
                "journal_id": journal.id,
                "date": today - timedelta(days=4),
                "payment_ref": "Office Space Lease",
                "amount": -850.0,
            }
        )
        env.flush_all()

    def _shoot(
        self,
        filename,
        url,
        ready_js,
        scheme="light",
        viewport="desktop",
        after_js="",
    ):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        settings = self.env["res.users.settings"]._find_or_create_for_user(
            self.admin
        )
        settings.color_scheme = scheme
        old_size = self.browser_size
        self.browser_size = (
            "390x844" if viewport == "mobile" else "1600x900"
        )
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK):].strip()
                future = browser._websocket_send(
                    "Page.captureScreenshot", with_future=True
                )

                def save(done, target=target):
                    target.write_bytes(
                        base64.b64decode(done.result(timeout=0)["data"])
                    )

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        template = """
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
      try { if (pred()) { return; } } catch (e) {}
      await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
  };
  __READY__
  await sleep(1200);
  __AFTER__
  await sleep(1200);
  console.log(__MARK__);
  await sleep(1500);
  console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""
        code = (
            template.replace("__READY__", ready_js)
            .replace("__AFTER__", after_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        try:
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    url,
                    code,
                    login="admin",
                    cookies={
                        "cids": str(self.company.id),
                        "color_scheme": scheme,
                    },
                    timeout=120,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def test_bank_matching_screens(self):
        url = (
            "/odoo/action-account_accountant."
            "action_bank_statement_line_transactions_kanban"
            f"?cids={self.company.id}"
        )
        ready = (
            "await until(() => document.querySelector('.o_bank_rec_card'), "
            "'bank matching card');"
        )
        self._shoot("02-bank-matching-kanban.png", url, ready, scheme="light")
        if self.has_theme:
            self._shoot(
                "02-bank-matching-kanban-dark.png",
                url,
                ready,
                scheme="dark",
            )
        self._shoot(
            "02-bank-matching-kanban.mobile.png",
            url,
            ready,
            scheme="light",
            viewport="mobile",
        )

    def test_edit_line_dialogs(self):
        url = (
            "/odoo/action-account_accountant."
            "action_bank_statement_line_transactions_kanban"
            f"?cids={self.company.id}"
        )
        ready = (
            "await until(() => document.querySelector('.o_bank_rec_card'), "
            "'bank matching card');"
        )
        open_normal = (
            "const env = odoo.__WOWL_DEBUG__.root.env;"
            "const act = await env.services.orm.call("
            "'account.bank.statement.line', 'edit_reconcile_line', "
            f"[[{self.normal_card_id}], {self.normal_line_id}, null]);"
            "await env.services.action.doAction(act);"
            "await until(() => document.querySelector("
            "'.o_bank_rec_edit_line_form'), 'normal edit dialog');"
        )
        self._shoot(
            "05-edit-line-dialog.png",
            url,
            ready,
            after_js=open_normal,
        )
        open_suspense = (
            "const env = odoo.__WOWL_DEBUG__.root.env;"
            "const act = await env.services.orm.call("
            "'account.bank.statement.line', 'edit_reconcile_line', "
            f"[[{self.suspense_card_id}], {self.suspense_line_id}, null]);"
            "await env.services.action.doAction(act);"
            "await until(() => document.querySelector("
            "'.o_bank_rec_edit_line_form'), 'suspense edit dialog');"
        )
        self._shoot(
            "06-edit-line-suspense-dialog.png",
            url,
            ready,
            after_js=open_suspense,
        )

    def test_bank_dashboard(self):
        url = (
            "/odoo/action-account.open_account_journal_dashboard_kanban"
            f"?cids={self.company.id}"
        )
        ready = (
            "await until(() => document.querySelector("
            "'#dashboard_bank_cash_balance'), 'bank dashboard card');"
        )
        self._shoot("01-accounting-dashboard.png", url, ready)
        self._shoot(
            "01-accounting-dashboard.mobile.png",
            url,
            ready,
            viewport="mobile",
        )

    def test_unsaved_invoice_has_no_widget(self):
        # Not a screenshot; guards the visual state that the widget is absent before save.
        invoice = self.env["account.move"].new({"move_type": "out_invoice"})
        self.assertFalse(invoice.invoice_outstanding_credits_debits_widget)

