# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand screenshots for Customer Batch Payments list states."""
import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "R1041_SCREENS"
MARK = "R1041_BATCH_SHOT "


@tagged("-standard", "account_batch_payment_screens", "post_install", "-at_install")
class TestBatchPaymentScreens(HttpCase):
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
        cls._prepare_batches()

    @classmethod
    def _prepare_batches(cls):
        env = cls.env
        company = cls.company
        journal = env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )
        cls.bank_journal = journal
        partner = env["res.partner"].create({"name": "Northwind Supply"})
        method = journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "manual"
        )[:1] or journal.inbound_payment_method_line_ids[:1]
        cls.method_line = method

        def payment(amount, memo):
            pay = env["account.payment"].create(
                {
                    "payment_type": "inbound",
                    "partner_type": "customer",
                    "partner_id": partner.id,
                    "amount": amount,
                    "memo": memo,
                    "journal_id": journal.id,
                    "payment_method_line_id": method.id,
                    "company_id": company.id,
                }
            )
            pay.action_post()
            return pay

        p1 = payment(2400.0, "Invoice 1")
        p2 = payment(1800.0, "Invoice 2")
        sent = env["account.batch.payment"].browse(
            (p1 | p2).create_batch_payment()["res_id"]
        )
        sent.validate_batch()
        cls.sent_batch = sent
        p3 = payment(3200.0, "Invoice 3")
        draft = env["account.batch.payment"].browse(
            p3.create_batch_payment()["res_id"]
        )
        cls.draft_batch = draft
        env.flush_all()

    def _shoot(self, filename, url, ready_js, scheme="light", viewport="desktop"):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)
        settings.color_scheme = scheme
        old_size = self.browser_size
        self.browser_size = "390x844" if viewport == "mobile" else "1600x900"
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

        code = (
            """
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
  console.log(__MARK__);
  await sleep(1500);
  console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""
        )
        code = code.replace("__READY__", ready_js).replace(
            "__MARK__", json.dumps(MARK + filename)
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

    def test_batch_payment_screens(self):
        url = (
            f"/odoo/action-account_batch_payment.action_batch_payment_in"
            f"?cids={self.company.id}"
        )
        ready = (
            "await until(() => document.querySelector("
            "'.o_data_row, .o_bp_kanban .o_kanban_record'), 'batch list rows');"
        )
        self._shoot(
            "01-batch-payments-list.png",
            url,
            ready,
            scheme="light",
        )
        if self.has_theme:
            self._shoot(
                "02-batch-payments-list-dark.png",
                url,
                ready,
                scheme="dark",
            )
        self._shoot(
            "03-batch-payments-list.mobile.png",
            url,
            ready,
            scheme="light",
            viewport="mobile",
        )

    def test_batch_payment_form_screen(self):
        url = (
            f"/odoo/action-account_batch_payment.action_batch_payment_in/"
            f"{self.sent_batch.id}?cids={self.company.id}"
        )
        ready = (
            "await until(() => document.querySelector('.o_bp_form'), "
            "'batch form');"
        )
        self._shoot("04-batch-payment-sent.png", url, ready)

