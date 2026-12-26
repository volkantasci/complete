# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand screenshots for the MPS grid states (spec S1, scenario A28).

Skipped unless ``MPS_SCREENS`` is set. Run on a database where ``mrp_mps`` is
installed, with a folder mounted and passed to ``--screenshots``::

    podman compose -f docker/compose.yaml run --rm -e MPS_SCREENS=1 \
        -v ./.cache/mrp_mps_screens:/mnt/shots odoo \
        odoo -d <db> -i mrp_mps --test-tags mrp_mps_screens \
        --screenshots /mnt/shots --stop-after-init

The test seeds four product schedules and captures the light grid, a focused
zero replenish cell, the dark grid and focused zero cell on dark, and the
390x844 mobile grid into the mounted screenshots folder.
"""
import base64
import json
import os
import pathlib
import unittest
from datetime import datetime
from unittest import mock

import odoo
from dateutil.relativedelta import relativedelta
from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "MPS_SCREENS"
MARK = "MPS_SHOT "
URL = "/odoo/action-mrp_mps.action_mrp_mps"

WAIT_FOR = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
        try { if (pred()) { return; } } catch (e) { /* not ready */ }
        await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
};
"""

READY_JS = """
await until(
    () => document.querySelectorAll('.o_mps_line').length >= 4,
    'four MPS schedule lines'
);
await until(
    () => document.querySelectorAll('.o_mps_input.o_mps_replenish_input').length > 0,
    'MPS replenish inputs'
);
"""

FOCUS_ZERO_JS = """
const zeroReplenish = [...document.querySelectorAll(
    '.o_mps_input.o_mps_replenish_input'
)].find((el) => Number(el.value || 0) === 0 && !el.disabled);
if (!zeroReplenish) {
    throw new Error('no zero replenish input found to focus');
}
zeroReplenish.focus();
await sleep(250);
"""

SHOT_JS = """
(async () => {
    __WAIT_FOR__
    await sleep(900);
    console.log(__MARK__);
    await sleep(1400);
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""


@tagged("-standard", "mrp_mps_screens", "post_install", "-at_install")
class TestMpsScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({
            "lang": "en_US",
            "group_ids": [Command.link(cls.env.ref("mrp.group_mrp_manager").id)],
        })
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        cls.warehouse = env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        stock_location = cls.warehouse.lot_stock_id
        vendor = env["res.partner"].create({
            "name": "MPS Capture Vendor",
            "is_company": True,
        })
        today = fields.Date.context_today(env.user)
        # The on-hand stock was booked before the first displayed period so it
        # counts as period-zero starting inventory.
        previous_month = today.replace(day=1) - relativedelta(days=1)
        previous_date = datetime(
            previous_month.year, previous_month.month, 15, 10, 0, 0
        )
        next_month = today.replace(day=1) + relativedelta(months=1)
        next_date = datetime(next_month.year, next_month.month, 15, 8, 0, 0)

        def product(code, name):
            return env["product.product"].create({
                "name": name,
                "default_code": code,
                "type": "consu",
                "is_storable": True,
                "standard_price": 10.0,
            })

        products = [
            (product("MPS-1000", "MPS Desk Frame"), 0.0),
            (product("MPS-2000", "MPS Chair Shell"), 5.0),
            (product("MPS-3000", "MPS Side Panel"), 0.0),
            (product("MPS-4000", "MPS Bracket"), 12.0),
        ]
        # MPS-3000 is ordered in the first period below, so it needs a vendor and route.
        buy_route = env.ref("purchase_stock.route_warehouse0_buy")
        buy_route.product_selectable = True
        products[2][0].write({"route_ids": [Command.set([buy_route.id])]})
        env["product.supplierinfo"].create({
            "partner_id": vendor.id,
            "product_tmpl_id": products[2][0].product_tmpl_id.id,
            "price": 10.0,
            "min_qty": 0.0,
            "delay": 0,
            "company_id": cls.company.id,
        })
        for prod, on_hand in products:
            if on_hand:
                quant = (
                    env["stock.quant"]
                    .with_context(inventory_mode=True)
                    .create([{
                        "product_id": prod.id,
                        "inventory_quantity": on_hand,
                        "location_id": stock_location.id,
                    }])
                )
                quant.action_apply_inventory(date=previous_date)
        schedules = {}
        for index, (prod, _on_hand) in enumerate(products):
            schedule = env["mrp.production.schedule"].create({
                "product_id": prod.id,
                "warehouse_id": cls.warehouse.id,
                "company_id": cls.company.id,
                "forecast_target_qty": 10.0 if index else 0.0,
                "replenish_trigger": "manual",
            })
            schedules[prod.default_code] = schedule
        schedules["MPS-3000"].set_forecast_qty(0, 25.0)
        schedules["MPS-3000"].set_forecast_qty(1, 15.0)
        # Ordering the first period of MPS-3000 gives its replenish cell the
        # baseline launched (grey) fill, while a manual override on MPS-2000
        # shows the baseline manual (soft blue) fill.
        schedules["MPS-3000"].action_replenish(based_on_lead_time=False)
        schedules["MPS-2000"].set_replenish_qty(2, 4.0)
        # A draft RFQ due in the second period turns the zero replenish cell of
        # the second schedule into an excess (soft red) cell.
        env["purchase.order"].create({
            "partner_id": vendor.id,
            "order_line": [Command.create({
                "product_id": products[1][0].id,
                "product_qty": 5.0,
                "uom_id": products[1][0].uom_id.id,
                "price_unit": 10.0,
                "name": products[1][0].name,
                "date_planned": next_date,
            })],
        })
        env.flush_all()
        cls.schedules = schedules

    def _shoot(self, filename, ready_js, scheme="light", viewport="desktop"):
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
            SHOT_JS.replace("__WAIT_FOR__", WAIT_FOR + ready_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        try:
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):
                self.browser_js(
                    URL,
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

    def test_S1_mps_grid_screenshots(self):
        self._shoot("mps_grid.png", READY_JS, scheme="light", viewport="desktop")
        self._shoot(
            "mps_zero_focus.png",
            READY_JS + FOCUS_ZERO_JS,
            scheme="light",
            viewport="desktop",
        )
        self._shoot("mps_grid.mobile.png", READY_JS, scheme="light", viewport="mobile")
        if self.has_theme:
            self._shoot("mps_grid.dark.png", READY_JS, scheme="dark", viewport="desktop")
            self._shoot(
                "mps_zero_focus.dark.png",
                READY_JS + FOCUS_ZERO_JS,
                scheme="dark",
                viewport="desktop",
            )
