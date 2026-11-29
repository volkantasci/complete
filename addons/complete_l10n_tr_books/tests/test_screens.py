# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the legal books, taken on demand (not part of the normal run).

Skipped unless ``TR1_SCREENS`` is set; tagged ``complete_l10n_tr_books_screens`` and
``-standard`` so that no other run picks it up. Run it on a database with demo data where
``l10n_tr`` and ``web_enterprise`` (for the dark scheme) are installed, with a folder mounted
and given as ``--screenshots``::

    ... run --rm -e TR1_SCREENS=1 -v ./.cache/tr1/books:/mnt/shots odoo odoo -d <db> \\
        -i l10n_tr,web_enterprise,complete_l10n_tr_books \\
        --test-tags complete_l10n_tr_books_screens --screenshots /mnt/shots --stop-after-init

As the administrator of l10n_tr's demo company, for the current fiscal year: the wizard (13),
the journal (10), the general ledger (11) and the trial balance (12), each once light and once
dark (``-dark``), 1600x900.
"""

import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "TR1_SCREENS"
MARK = "trbooks-shot "

OPEN = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const until = async (check, what) => {
        for (let i = 0; i < 300; i++) {
            try { if (check()) { return; } } catch { /* not there yet */ }
            await sleep(100);
        }
        throw new Error("timeout waiting for " + what);
    };
    const env = odoo.__WOWL_DEBUG__.root.env;
    await env.services.action.doAction(%(action)s);
    await until(%(ready)s, %(name)s);
    await sleep(1500);
    console.log(%(mark)s);
    await sleep(1500);
    console.log("test successful");
})();
"""

IN_REPORT = (
    "() => { const frame = document.querySelector('iframe'); "
    "return frame && frame.contentDocument && "
    "frame.contentDocument.querySelector('.o_tr_book table'); }"
)
IN_WIZARD = "() => document.querySelector('.modal .o_form_view [name=\"book\"]')"


@tagged("-standard", "complete_l10n_tr_books_screens", "post_install", "-at_install")
class TestTrBookScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"the screenshots are taken only with {FLAG} set")
        super().setUpClass()
        cls.has_theme = bool(
            cls.env["ir.module.module"].search_count(
                [("name", "=", "web_enterprise"), ("state", "=", "installed")]
            )
        )
        cls.company = cls.env.ref("base.demo_company_tr")
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write(
            {
                "company_ids": [Command.link(cls.company.id)],
                "company_id": cls.company.id,
                "lang": "en_US",
            }
        )
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls._book_entries()

    @classmethod
    def _book_entries(cls):
        """A few entries of the current year, so that each book has lines to show."""
        company = cls.company
        ref = cls.env["account.chart.template"].with_company(company).ref
        misc = cls.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "general")], limit=1
        )
        start, _end = company._tr_book_fiscal_year(fields.Date.today())
        today = fields.Date.today()
        plan = [
            (0, "tr100", "tr500", 250000.0, "Opening entry"),
            (9, "tr102", "tr100", 120000.0, "Cash deposited at the bank"),
            (20, "tr153", "tr320", 64000.0, "Goods bought on credit"),
            (31, "tr120", "tr600", 98000.0, "Sales invoice"),
            (31, "tr770", "tr100", 4200.0, "Office rent"),
            (45, "tr102", "tr120", 50000.0, "Customer collection"),
            (60, "tr320", "tr102", 30000.0, "Supplier payment"),
            (75, "tr1200001", "tr600", 15500.0, "Sales invoice, branch customer"),
        ]
        sub = cls.env["account.account"].create(
            {
                "code": "1200001",
                "name": "Customers - Branch",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_ids": [company.id],
            }
        )

        def account(xmlid):
            if xmlid == "tr1200001":
                return sub
            if xmlid in ("tr100", "tr102"):
                kind = "cash" if xmlid == "tr100" else "bank"
                journal = cls.env["account.journal"].search(
                    [("company_id", "=", company.id), ("type", "=", kind)], limit=1
                )
                return journal.default_account_id
            return ref(xmlid)

        for offset, debit, credit, amount, label in plan:
            day = min(fields.Date.add(start, days=offset), today)
            move = cls.env["account.move"].create(
                {
                    "move_type": "entry",
                    "date": day,
                    "journal_id": misc.id,
                    "company_id": company.id,
                    "ref": label,
                    "line_ids": [
                        Command.create(
                            {"account_id": account(debit).id, "debit": amount, "name": label}
                        ),
                        Command.create(
                            {"account_id": account(credit).id, "credit": amount, "name": label}
                        ),
                    ],
                }
            )
            move.action_post()

    def _scheme(self, scheme):
        settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)
        if "color_scheme" in settings._fields:
            settings.color_scheme = scheme

    def _shoot(self, name, action, ready):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002 - the browser's name
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK) :].strip()
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        for scheme in ("light", "dark"):
            if scheme == "dark" and not self.has_theme:
                continue
            self._scheme(scheme)
            file_name = f"{name}{'-dark' if scheme == 'dark' else ''}.png"
            code = OPEN % {
                "action": json.dumps(action, default=str),
                "ready": ready,
                "name": json.dumps(name),
                "mark": json.dumps(MARK + file_name),
            }
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    "/odoo",
                    code,
                    ready="!!(odoo.__WOWL_DEBUG__ && odoo.__WOWL_DEBUG__.root.env.services.action)",
                    login="admin",
                    cookies={"cids": str(self.company.id)},
                    timeout=120,
                )
        self._scheme("light")

    def _wizard(self, book):
        return (
            self.env["complete.tr.book.wizard"]
            .with_user(self.admin)
            .with_company(self.company)
            .create({"book": book, "company_id": self.company.id})
        )

    def test_10_journal(self):
        action = self._wizard("journal").button_export_html()
        self._shoot("10-journal-book", action, IN_REPORT)

    def test_11_general_ledger(self):
        action = self._wizard("ledger").button_export_html()
        self._shoot("11-general-ledger-book", action, IN_REPORT)

    def test_12_trial_balance(self):
        action = self._wizard("trial").button_export_html()
        self._shoot("12-trial-balance-book", action, IN_REPORT)

    def test_14_journal_pdf(self):
        """The printed journal, to check the carried totals at the page ends by eye."""
        wizard = self._wizard("journal")
        wizard.lines_per_page = 20
        self.env.flush_all()
        content, _kind = (
            self.env["ir.actions.report"]
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf(
                "complete_l10n_tr_books.report_journal_book",
                wizard.ids,
                data=wizard._prepare_report_data(),
            )
        )
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "14-journal-book.pdf").write_bytes(content)

    def test_13_wizard(self):
        action = "complete_l10n_tr_books.action_tr_trial_book"
        self._shoot("13-book-wizard", action, IN_WIZARD)
