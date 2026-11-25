# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshots of the statements, taken on demand (not part of the normal run).

Skipped unless ``TR1_SCREENS`` is set; tag ``complete_l10n_tr_statements_screens``. Run as the
administrator on a database with demo data, ``l10n_tr`` and ``web_enterprise`` (dark scheme), the
Turkish demo company current, the end date today::

    ... run --rm -e TR1_SCREENS=1 -v ./.cache/tr1/statements:/mnt/shots odoo odoo \\
        -d <db> -i l10n_tr,web_enterprise,complete_l10n_tr_statements \\
        --test-tags complete_l10n_tr_statements_screens --screenshots /mnt/shots \\
        --stop-after-init

Files (desktop 1600x900, light and ``-dark``): 01-balance-sheet, 02-income-statement,
03-statement-dialog.
"""

import base64
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "TR1_SCREENS"
MARK = "tr1-shot "
DIALOG = ".modal .o_form_view [name='date_end']"
TABLE = ".oe_mis_builder_content table .mis_builder_amount"


@tagged("-standard", "complete_l10n_tr_statements_screens", "post_install", "-at_install")
class TestTrStatementScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"the screenshots are taken only with {FLAG} set")
        super().setUpClass()
        cls.company = cls.env.ref("base.demo_company_tr")
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write(
            {
                "company_ids": [odoo.Command.link(cls.company.id)],
                "company_id": cls.company.id,
                "lang": "en_US",
            }
        )
        cls.has_theme = bool(
            cls.env["ir.module.module"].search_count(
                [("name", "=", "web_enterprise"), ("state", "=", "installed")]
            )
        )

    def _shoot(self, action, steps):
        """Open ``action`` once per scheme, run the JS ``steps`` (which log the marks)."""
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        original = ChromeBrowser._handle_console
        for scheme in ("light", "dark") if self.has_theme else ("light",):
            suffix = "-dark.png" if scheme == "dark" else ".png"
            if self.has_theme:
                settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)
                settings.color_scheme = scheme

            def handle(browser, type=None, args=None, suffix=suffix, **kw):  # noqa: A002
                text = str(browser._from_remoteobject(args[0])) if args else ""
                if text.startswith(MARK):
                    target = folder / f"{text[len(MARK):].strip()}{suffix}"
                    future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                    def save(done, target=target):
                        target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                    future.add_done_callback(save)
                return original(browser, type=type, args=args, **kw)

            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    f"/odoo/action-{action}?cids={self.company.id}",
                    WAIT + steps + "console.log('test successful'); })();",
                    ready=f"!!document.querySelector(\"{DIALOG}\")",
                    login="admin",
                    timeout=120,
                    cookies={"color_scheme": scheme, "cids": str(self.company.id)},
                )

    def test_balance_sheet(self):
        self._shoot(
            "complete_l10n_tr_statements.tr_st_action_balance",
            SETTLE + "console.log('tr1-shot 03-statement-dialog'); await sleep(1500);"
            + SHOW + "console.log('tr1-shot 01-balance-sheet'); await sleep(1500);",
        )

    def test_income_statement(self):
        self._shoot(
            "complete_l10n_tr_statements.tr_st_action_income",
            SHOW + "console.log('tr1-shot 02-income-statement'); await sleep(1500);",
        )


WAIT = f"""(async () => {{
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const until = async (sel) => {{
        for (let i = 0; i < 240 && !document.querySelector(sel); i++) await sleep(250);
        if (!document.querySelector(sel)) throw new Error('not found: ' + sel);
    }};
    document.head.appendChild(Object.assign(document.createElement('style'),
        {{textContent: '* {{ scrollbar-width: none !important; }}'}}));
    await until("{DIALOG}");
"""
SETTLE = "await sleep(1200);"
SHOW = f"""
    document.querySelector(".modal button[name='action_show']").click();
    await until("{TABLE}");
    await sleep(1500);
"""
