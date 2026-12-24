# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand screenshots of the Wave R1 report surfaces.

Skipped unless `AR_REPORTS_SCREENS` is set. Run on a database where
`account_reports` is installed, with a folder mounted and passed to
`--screenshots`::

    ... run --rm -e AR_REPORTS_SCREENS=1 -v ./.cache/ar_screens:/mnt/shots odoo \
        odoo -d <db> -i account_reports --test-tags account_reports_screens \
        --screenshots /mnt/shots --stop-after-init

Desktop (1600x900) and mobile (390x844) captures are produced for the deferred
account warning cell and its popover, the deferred expense warning strip, and the
Tax Returns / Working Files empty states.
"""

import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import ChromeBrowser

from .test_account_reports import AccountReportsTestBase

FLAG = "AR_REPORTS_SCREENS"
MARK = "ar-reports-shot "

OPEN_JS = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const waitFor = async (check, what) => {
        for (let i = 0; i < 300; i++) {
            try { if (check()) { return; } } catch { /* not ready */ }
            await sleep(100);
        }
        throw new Error("timeout waiting for " + what);
    };
    %(body)s
    await sleep(900);
    console.log(%(mark)s);
    await sleep(1400);
    console.log("test successful");
})();
"""


class _AccountReportsScreensMixin:
    name_suffix = ""

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"the screenshots are taken only with {FLAG} set")
        super().setUpClass()
        prepay = cls._account(cls.company, "asset_prepayments")
        cls.company.sudo().deferred_expense_account_id = prepay.id
        cls._post_entry(
            cls.company,
            cls.misc_j,
            fields.Date.today(),
            [(prepay, 180.0, 0.0, None), (cls.exp_acc, 0.0, 180.0, None)],
        )

    def _shoot(self, name, url, body, ready):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002 - browser API name
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK) :].strip()
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        code = OPEN_JS % {
            "body": body,
            "mark": json.dumps(MARK + f"{name}{self.name_suffix}.png"),
        }
        with mock.patch.object(ChromeBrowser, "_handle_console", handle):
            self.browser_js(
                url,
                code,
                ready=ready,
                login="admin",
                cookies={"cids": str(self.company.id)},
                timeout=120,
            )

    def test_18_deferred_account_warning(self):
        body = """
            await waitFor(() => document.querySelector('.o_ar_root tbody tr'), 'report rows');
            const oca = [...document.querySelectorAll('.o_ar_root tbody tr')]
                .find((tr) => (tr.textContent || '').includes('Other Current Assets'));
            if (!oca) throw new Error('Other Current Assets not found');
            oca.querySelector('.o_ar_fold_btn').click();
            await waitFor(() => document.querySelector('.o_ar_deferral_warning'), 'warning icon');
        """
        self._shoot(
            "18-deferred-account-warning",
            "/odoo/balance-sheet",
            body,
            "!!document.querySelector('.o_ar_root tbody tr')",
        )

    def test_19_deferral_warning_popover(self):
        body = """
            await waitFor(() => document.querySelector('.o_ar_root tbody tr'), 'report rows');
            const oca = [...document.querySelectorAll('.o_ar_root tbody tr')]
                .find((tr) => (tr.textContent || '').includes('Other Current Assets'));
            oca.querySelector('.o_ar_fold_btn').click();
            await waitFor(() => document.querySelector('.o_ar_deferral_warning'), 'warning icon');
            document.querySelector('.o_ar_deferral_warning').click();
            await waitFor(() => document.querySelector('.o_ar_deferral_popover'), 'popover');
        """
        self._shoot(
            "19-deferral-warning-popover",
            "/odoo/balance-sheet",
            body,
            "!!document.querySelector('.o_ar_root tbody tr')",
        )

    def test_20_deferred_expense_warning(self):
        body = """
            await waitFor(() => document.querySelector('.o_ar_root'), 'deferred expense report');
            await waitFor(
                () => [...document.querySelectorAll('.o_ar_banner')]
                    .some((el) => (el.textContent || '').includes('default deferred account')),
                'deferred account warning strip'
            );
        """
        self._shoot(
            "20-deferred-expense-warning",
            "/odoo/deferred-expense",
            body,
            "!!document.querySelector('.o_ar_root')",
        )

    def test_21_tax_returns_empty(self):
        body = """
            await waitFor(
                () => document.body.textContent.includes('Nothing left to file'),
                'Tax Returns empty state'
            );
            await waitFor(() => document.querySelector('.o_view_nocontent'), 'empty helper');
        """
        self._shoot(
            "21-tax-returns-empty",
            "/odoo/action-account_reports.action_view_account_return",
            body,
            "!!document.querySelector('.o_kanban_renderer')",
        )

    def test_22_working_files_empty(self):
        body = """
            await waitFor(
                () => document.body.textContent.includes('No pending working files!'),
                'Working Files empty state'
            );
            await waitFor(() => document.querySelector('.o_view_nocontent'), 'empty helper');
        """
        self._shoot(
            "22-working-files-empty",
            "/odoo/action-account_reports.action_view_account_audit",
            body,
            "!!document.querySelector('.o_kanban_renderer')",
        )


@tagged("-standard", "account_reports_screens", "post_install", "-at_install")
class TestAccountReportsScreens(_AccountReportsScreensMixin, AccountReportsTestBase):
    browser_size = "1600x900"
    allow_inherited_tests_method = True


@tagged("-standard", "account_reports_screens", "post_install", "-at_install")
class TestAccountReportsScreensMobile(_AccountReportsScreensMixin, AccountReportsTestBase):
    browser_size = "390x844"
    name_suffix = "-mobile"
    allow_inherited_tests_method = True
