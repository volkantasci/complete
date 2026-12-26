# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""On-demand Complete reference screenshots for the batch 042 Nilvera surfaces.

Skipped unless R1042_SCREENS is set. Run against a database with web_enterprise
installed (for the dark scheme) and mount the documentation folder as
--screenshots::

    podman compose -f docker/compose.yaml run --rm -e R1042_SCREENS=1 \
        -v "$PWD/docs/assets/l10n_tr_nilvera_edispatch_quality:/mnt/shots" odoo \
        odoo -d test_042_shots -i l10n_tr_nilvera_edispatch_quality,web_enterprise \
        --test-tags l10n_tr_nilvera_edispatch_quality_screens \
        --screenshots /mnt/shots --stop-after-init
"""
import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

from .ui_data import build_scene

FLAG = "R1042_SCREENS"
MARK = "R1042_SHOT "

FORM_READY = (
    "await until(() => document.querySelector('.o_form_view'), 'picking form');"
    "await until(() => document.querySelector('div[name=\"nilvera_response_div\"] .badge'),"
    " 'response status badge');"
)
LIST_READY = (
    "await until(() => document.querySelector('.o_list_view, .o_kanban_view'), 'transfer list');"
    "await until(() => document.querySelectorAll('.o_data_row, .o_kanban_record').length >= 1,"
    " 'list rows');"
)
EDISPATCH_TAB = (
    "const tab = await until(() => Array.from(document.querySelectorAll('.nav-link'))"
    ".find((el) => (el.textContent || '').trim() === 'e-Dispatch'), 'e-Dispatch tab');"
    "tab.click();"
    "await until(() => document.querySelector('[name=\"l10n_tr_nilvera_edispatch_xml_id\"]'),"
    " 'e-Dispatch tab content');"
)
ENABLE_RESPONSE_COLUMN = (
    "const toggle = await until(() => document.querySelector("
    "'.o_optional_columns_dropdown_toggle'), 'optional columns toggle');"
    "toggle.click();"
    "const cb = await until(() => document.querySelector("
    "'.o_optional_columns_dropdown input[name=\"l10n_tr_nilvera_response_status\"]'),"
    " 'response status optional checkbox');"
    "cb.click();"
    "await until(() => document.querySelector("
    "'th[data-name=\"l10n_tr_nilvera_response_status\"]'), 'response status header');"
    "document.querySelector('.o_list_table thead').click();"
    "await sleep(600);"
)


@tagged("-standard", "l10n_tr_nilvera_edispatch_quality_screens", "post_install", "-at_install")
class TestTrNilveraScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.scene = build_scene(cls.env)
        cls.company = cls.scene["company"]
        cls.admin = cls.scene["admin"]
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields

    def _form_url(self, pick):
        return (
            f"/odoo/action-stock.action_picking_tree_all/{pick.id}"
            f"?cids={self.company.id}"
        )

    def _list_url(self):
        return f"/odoo/action-stock.action_picking_tree_all?cids={self.company.id}"

    def _shoot(self, filename, url, ready_js, scheme="light", viewport="desktop", after_js=""):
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
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        template = """
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
      try { if (pred()) { return pred(); } } catch (e) {}
      await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
  };
  const clickEl = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  __READY__
  await sleep(1200);
  __AFTER__
  await sleep(1400);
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

    def test_a12_form_screens(self):
        waiting_ready = self.scene["waiting_ready"]
        ready_not_sent = self.scene["ready_not_sent"]
        waiting_not_ready = self.scene["waiting_not_ready"]
        self._shoot(
            "04-picking-ready-send-response.png",
            self._form_url(ready_not_sent),
            FORM_READY,
        )
        self._shoot(
            "05-picking-response-status-and-serial.png",
            self._form_url(waiting_not_ready),
            FORM_READY,
            after_js=EDISPATCH_TAB,
        )
        self._shoot(
            "06-picking-waiting-ready.png",
            self._form_url(waiting_ready),
            FORM_READY,
        )
        self._shoot(
            "06-picking-waiting-ready.mobile.png",
            self._form_url(waiting_ready),
            FORM_READY,
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot(
                "06-picking-waiting-ready.dark.png",
                self._form_url(waiting_ready),
                FORM_READY,
                scheme="dark",
            )

    def test_a13_list_screens(self):
        self._shoot("07-transfers-list.png", self._list_url(), LIST_READY)
        self._shoot(
            "07-transfers-list.mobile.png",
            self._list_url(),
            LIST_READY,
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot(
                "07-transfers-list.dark.png",
                self._list_url(),
                LIST_READY,
                scheme="dark",
            )
        self._shoot(
            "07-transfers-list-response-column.png",
            self._list_url(),
            LIST_READY,
            after_js=ENABLE_RESPONSE_COLUMN,
        )
