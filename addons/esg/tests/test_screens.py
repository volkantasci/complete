# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""On-demand screenshots of the Other Emissions form, emitted-emissions list
and emission-factor form (S3).

Skipped unless ``ESG_SCREENS`` is set. Run on a database with ``esg`` installed,
with a screenshots folder mounted and passed to ``--screenshots``::

    podman compose --env-file docker/versions.env --env-file docker/.env \
        -f docker/compose.yaml run --rm -e ESG_SCREENS=1 \
        -v "$PWD/.cache/esg_screens:/mnt/shots" odoo odoo -d <db> -i esg \
        --test-tags /esg --screenshots /mnt/shots --stop-after-init

The captured states are the Other Emission form with both dates and with an
empty end date at desktop, mobile and dark, the emitted-emissions list in both
states, and the emission-factor form with its gas table (light and dark).
"""

import base64
import json
import os
import pathlib
import unittest
from unittest import mock

import odoo
from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "ESG_SCREENS"
MARK = "esg-shot "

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


@tagged("-standard", "esg_screens", "post_install", "-at_install")
class TestEsgScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"the screenshots are taken only with {FLAG} set")
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.name = "My Company (San Francisco)"
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US", "tour_enabled": False})
        multi_company = cls.env.ref("base.group_multi_company", raise_if_not_found=False)
        if multi_company:
            cls.admin.write({"group_ids": [Command.link(multi_company.id)]})
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        usd = cls.env.ref("base.USD")
        usd.active = True
        env = cls.env
        direct = env.ref("esg.esg_emission_source_direct_1")
        neutral = env.ref("esg.esg_emission_source_neutral")
        ademe = env.ref("esg.esg_database_ademe")
        ipcc = env.ref("esg.esg_database_ipcc")
        zone = env.ref("esg.esg_activity_type_transport")
        litre = env.ref("uom.product_uom_litre")
        cls.zero = env["esg.emission.factor"].create(
            {
                "name": "Zero Emission",
                "code": "zero-s3",
                "source_id": neutral.id,
                "database_id": ipcc.id,
                "compute_method": "monetary",
                "currency_id": usd.id,
                "esg_uncertainty_value": 0.3,
                "esg_emissions_value": 0.0,
            }
        )
        gas_specs = (
            ("esg_gas_co2", 2.68, zone),
            ("esg_gas_ch4", 0.0001, zone),
            ("esg_gas_n2o", 0.0003, False),
            ("esg_gas_hfc_134a", 0.00005, False),
            ("esg_gas_pfc_14", 0.00002, False),
            ("esg_gas_sf6", 0.00001, False),
        )
        cls.diesel = env["esg.emission.factor"].create(
            {
                "name": "Diesel (Transport)",
                "code": "diesel-s3",
                "source_id": direct.id,
                "database_id": ademe.id,
                "compute_method": "physically",
                "uom_id": litre.id,
                "esg_uncertainty_value": 0.5,
                "region": "Europe",
                "gas_line_ids": [
                    Command.create(
                        {
                            "gas_id": env.ref(f"esg.{gas_xmlid}").id,
                            "quantity": quantity,
                            "activity_type_id": activity.id if activity else False,
                        }
                    )
                    for gas_xmlid, quantity, activity in gas_specs
                ],
            }
        )
        cls.emission = env["esg.other.emission"].create(
            {
                "name": "R1 Office Heating",
                "company_id": cls.company.id,
                "date": "2026-11-01",
                "date_end": "2026-11-30",
                "esg_emission_factor_id": cls.zero.id,
                "quantity": 25,
            }
        )
        for name, factor, date, date_end, quantity in (
            ("R1 Warehouse Lighting", cls.zero, "2026-10-05", "2026-10-31", 10),
            ("R1 Fleet Delivery", cls.diesel, "2026-09-12", "2026-09-30", 150),
            ("R1 Regional Travel", cls.diesel, "2026-08-03", "2026-08-28", 80),
            ("R1 Office Electricity", cls.zero, "2026-07-01", "2026-07-31", 40),
        ):
            env["esg.other.emission"].create(
                {
                    "name": name,
                    "company_id": cls.company.id,
                    "date": date,
                    "date_end": date_end,
                    "esg_emission_factor_id": factor.id,
                    "quantity": quantity,
                }
            )
        cls.env.flush_all()

    def _url(self, action_xmlid, record=None):
        action = self.env.ref(action_xmlid)
        base = f"/odoo/action-{action.id}"
        return f"{base}/{record.id}" if record else base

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
                    cookies={"cids": str(self.company.id), "color_scheme": scheme},
                    timeout=180,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def _form_ready(self, expect_end):
        if expect_end:
            return (
                "await until(() => document.querySelector('.o_form_view .o_esg_daterange'), 'date range');"
                " await until(() => document.querySelector('.o_form_view .o_esg_daterange .o_esg_daterange_arrow'), 'end date arrow');"
            )
        return (
            "await until(() => document.querySelector('.o_form_view .o_esg_daterange'), 'date range');"
            " await until(() => !document.querySelector('.o_form_view .o_esg_daterange .o_esg_daterange_arrow'), 'no end date arrow');"
        )

    def _list_ready(self, expect_end):
        if expect_end:
            return (
                "await until(() => document.querySelectorAll('.o_data_row').length >= 5, 'emitted rows');"
                " await until(() => [...document.querySelectorAll('.o_data_row')].some((row) => row.textContent.includes('R1 Office Heating') && row.querySelector('.o_esg_list_daterange .o_esg_daterange_arrow')), 'both-dates row');"
            )
        return (
            "await until(() => document.querySelectorAll('.o_data_row').length >= 5, 'emitted rows');"
            " await until(() => [...document.querySelectorAll('.o_data_row')].some((row) => row.textContent.includes('R1 Office Heating') && row.querySelector('.o_esg_list_daterange') && !row.querySelector('.o_esg_daterange_arrow')), 'start-only row');"
        )

    def test_s3_other_emission_form_and_emitted_list(self):
        form_url = self._url("esg.action_esg_emitted_emission", self.emission)
        list_url = self._url("esg.action_esg_emitted_emission")
        # Both dates.
        self._shoot("esg_other_emission_form.png", form_url, self._form_ready(True))
        self._shoot(
            "esg_other_emission_form_mobile.png",
            form_url,
            self._form_ready(True),
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot(
                "esg_other_emission_form_dark.png",
                form_url,
                self._form_ready(True),
                scheme="dark",
            )
        self._shoot("esg_emitted_emissions.png", list_url, self._list_ready(True))
        # Start date only: clear the end date and capture the empty-end states.
        self.emission.write({"date_end": False})
        self.env.flush_all()
        self._shoot(
            "esg_other_emission_form_empty_end.png",
            form_url,
            self._form_ready(False),
        )
        self._shoot(
            "esg_other_emission_form_empty_end_mobile.png",
            form_url,
            self._form_ready(False),
            viewport="mobile",
        )
        if self.has_theme:
            self._shoot(
                "esg_other_emission_form_empty_end_dark.png",
                form_url,
                self._form_ready(False),
                scheme="dark",
            )
        self._shoot(
            "esg_emitted_emissions_empty_end.png",
            list_url,
            self._list_ready(False),
        )

    def test_s3_emission_factor_form(self):
        factor_url = self._url("esg.action_esg_emission_factor", self.diesel)
        ready = (
            "await until(() => document.querySelectorAll('.o_form_view .o_data_row').length >= 6, 'six gas rows');"
        )
        self._shoot("esg_emission_factor_form.png", factor_url, ready)
        if self.has_theme:
            self._shoot(
                "esg_emission_factor_form_dark.png",
                factor_url,
                ready,
                scheme="dark",
            )
