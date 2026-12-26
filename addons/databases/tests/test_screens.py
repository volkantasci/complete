# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""On-demand screenshots of the Databases list and Settings form (S2).

Skipped unless ``DATABASES_SCREENS`` is set. Run on a database with ``databases``
installed, with a screenshots folder mounted and passed to ``--screenshots``::

    podman compose --env-file docker/versions.env --env-file docker/.env \
        -f docker/compose.yaml run --rm -e DATABASES_SCREENS=1 \
        -v "$PWD/.cache/databases_screens:/mnt/shots" odoo odoo \
        -d <db> -i databases --test-tags /databases --screenshots /mnt/shots \
        --stop-after-init

The files land in the mounted folder: the list (light, dark, mobile) and the
Settings-opened form (light with the list-aware pager at 1/2, dark and mobile
opened as direct record URLs with 1/1).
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

FLAG = "DATABASES_SCREENS"
MARK = "databases-shot "

SHOOT_JS = """
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
      try { if (pred()) { return; } } catch (e) {}
      await sleep(100);
    }
    throw new Error("timeout waiting for " + what);
  };
  __READY__
  await sleep(1200);
  __AFTER__
  await sleep(1200);
  console.log(__MARK__);
  await sleep(1500);
  console.log("test successful");
})().catch((e) => { console.error(e); throw e; });
"""


@tagged("-standard", "databases_screens", "post_install", "-at_install")
class TestDatabasesScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"the screenshots are taken only with {FLAG} set")
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US", "tour_enabled": False})
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        cls.alpha = cls.env["project.project"].sudo().create({
            "name": "R1 Fleet Alpha",
            "sequence": 10,
            "user_id": cls.admin.id,
            "database_hosting": "premise",
            "database_url": "https://alpha.example.com",
            "database_name": "alpha",
        })
        cls.beta = cls.env["project.project"].sudo().create({
            "name": "R1 Fleet Beta",
            "sequence": 20,
            "user_id": cls.admin.id,
            "database_hosting": "saas",
            "database_url": "https://beta.example.com",
            "database_name": "beta",
        })
        for project in (cls.alpha, cls.beta):
            cls.env["databases.user"].sudo().create({
                "project_id": project.id,
                "name": cls.admin.name,
                "login": cls.admin.login,
            })
        cls.env.flush_all()

    def _list_url(self):
        action = self.env.ref("databases.action_view_databases_all")
        return f"/odoo/action-{action.id}"

    def _record_url(self, record):
        action = self.env.ref("databases.action_view_databases_all")
        return f"/odoo/action-{action.id}/{record.id}"

    def _shoot(self, filename, url, ready_js, scheme="light", viewport="desktop", after_js=""):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)
        settings.color_scheme = scheme
        old_size = self.browser_size
        self.browser_size = "390x844" if viewport == "mobile" else "1600x900"
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002 - browser API name
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK):].strip()
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        code = (
            SHOOT_JS.replace("__READY__", ready_js)
            .replace("__AFTER__", after_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        try:
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    url,
                    code,
                    login="admin",
                    cookies={"cids": str(self.env.company.id), "color_scheme": scheme},
                    timeout=180,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def test_s2_databases_list_and_settings_form(self):
        list_url = self._list_url()
        list_ready = (
            "await until(() => document.body.textContent.includes('R1 Fleet Alpha') && document.body.textContent.includes('R1 Fleet Beta'), 'two database rows');"
        )
        self._shoot("databases_list.png", list_url, list_ready)
        self._shoot(
            "databases_list_mobile.png",
            list_url,
            list_ready,
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot("databases_list_dark.png", list_url, list_ready, scheme="dark")
        open_settings = (
            "const row = [...document.querySelectorAll('.o_databases_project_list .o_data_row')].find((r) => r.textContent.includes('R1 Fleet Alpha'));"
            " const btn = row && row.querySelector('.o_databases_settings_btn');"
            " if (!btn) throw new Error('Settings button missing');"
            " btn.click();"
            " await until(() => document.querySelector('.o_form_view [name=name] input, .o_form_view [name=name] textarea')?.value?.includes('R1 Fleet Alpha'), 'R1 Fleet Alpha form');"
            " await until(() => document.querySelector('.o_control_panel .o_pager_value')?.textContent.trim() === '1' && document.querySelector('.o_control_panel .o_pager_limit')?.textContent.trim() === '2', 'list-aware pager 1/2');"
        )
        self._shoot("databases_settings_form.png", list_url, list_ready, after_js=open_settings)
        record_ready = (
            "await until(() => document.querySelector('.o_form_view [name=name] input, .o_form_view [name=name] textarea')?.value?.includes('R1 Fleet Alpha'), 'R1 Fleet Alpha form');"
            " await until(() => document.querySelector('.o_control_panel .o_pager'), 'form pager');"
        )
        record_url = self._record_url(self.alpha)
        self._shoot(
            "databases_settings_form_mobile.png",
            record_url,
            record_ready,
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot(
                "databases_settings_form_dark.png",
                record_url,
                record_ready,
                scheme="dark",
            )
