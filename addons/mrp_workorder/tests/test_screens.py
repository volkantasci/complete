# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand browser checks and Complete reference screenshots for Shop Floor (spec S2).

Skipped unless ``MRP_WORKORDER_SCREENS`` is set. Run on a database where
``mrp_workorder`` is installed, with a writable folder mounted and passed to
``--screenshots``::

    podman compose -f docker/compose.yaml run --rm -e MRP_WORKORDER_SCREENS=1 \
        -v ./.cache/mrp_workorder_screens:/mnt/shots odoo \
        odoo -d <db> -i mrp_workorder --test-tags mrp_workorder_screens \
        --screenshots /mnt/shots --stop-after-init

The test seeds a small shop-floor dataset (one order with a work order, one order
without work orders, auto-closing operation type), checks the Produce footer rule in a
real browser, and captures the Overview, search menu (desktop, mobile, dark) and the
Manufacturing Settings demo-sheet link at 1600x900 / 390x844.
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

FLAG = "MRP_WORKORDER_SCREENS"
MARK = "MRP_WORKORDER_SHOT "

WAIT_FOR = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
        try { if (pred()) return; } catch (e) { /* not ready */ }
        await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
};
const openShopFloor = async () => {
    await until(() => document.querySelector('.o_sf_root'), 'shop floor root');
    const onboardBtn = document.querySelector('.o_sf_onboarding_cta_bar button');
    if (onboardBtn) {
        onboardBtn.click();
        await until(() => document.querySelector('.o_sf_wc_tile'), 'workcenter tiles');
        document.querySelectorAll('.o_sf_wc_tile').forEach((t) => {
            if (t.textContent.includes('Overview Bench')) t.click();
        });
        document.querySelector('.o_sf_modal_footer .o_sf_btn_primary').click();
        await until(() => !document.querySelector('.o_sf_modal'), 'onboarding closed');
    }
    await until(() => document.querySelectorAll('.o_sf_grid .o_sf_card').length >= 2, 'cards');
};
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

CHECK_PRODUCE_FOOTER_JS = """
(async () => {
    __WAIT_FOR__
    await openShopFloor();
    const cards = [...document.querySelectorAll('.o_sf_grid .o_sf_card')];
    const withWo = cards.find((c) => (c.textContent || '').includes('Overview Table'));
    const withoutWo = cards.find((c) => (c.textContent || '').includes('Overview Drawer'));
    if (!withWo || !withoutWo) throw new Error('overview cards missing');
    const footerText = (card) => (card.querySelector('.o_sf_card_footer')?.textContent || '');
    if (footerText(withWo).includes('Produce')) {
        throw new Error('order with work orders must not show a Produce footer');
    }
    if (!footerText(withoutWo).includes('Produce')) {
        throw new Error('order without work orders must show a Produce footer');
    }
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""


@tagged("-standard", "mrp_workorder_screens", "post_install", "-at_install")
class TestMrpWorkorderScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US"})
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        for xid in (
            "mrp.group_mrp_routings",
            "mrp_workorder.group_mrp_wo_shop_floor",
            "mrp_workorder.group_mrp_wo_tablet_timer",
        ):
            grp = env.ref(xid, raise_if_not_found=False)
            if grp:
                grp.sudo().write({"user_ids": [Command.link(cls.admin.id)]})
        company = env.company
        cls.company = company
        wc = env["mrp.workcenter"].create(
            {"name": "Overview Bench", "code": "OVB", "barcode": "WC-OVB", "company_id": company.id}
        )
        emp = cls.admin.employee_id
        if not emp:
            emp = env["hr.employee"].create(
                {"name": "Overview Operator", "user_id": cls.admin.id, "company_id": company.id}
            )
        env["hr.employee"].create({"name": "Overview Operator 2", "company_id": company.id})

        table = env["product.product"].create(
            {"name": "Overview Table", "default_code": "OV_TABLE", "is_storable": True}
        )
        drawer = env["product.product"].create(
            {"name": "Overview Drawer", "default_code": "OV_DRAWER", "is_storable": True}
        )
        bom_table = env["mrp.bom"].create(
            {
                "product_tmpl_id": table.product_tmpl_id.id,
                "product_id": table.id,
                "product_qty": 1.0,
                "company_id": company.id,
            }
        )
        op = env["mrp.routing.workcenter"].create(
            {
                "name": "Manual Assembly",
                "bom_id": bom_table.id,
                "workcenter_id": wc.id,
                "time_cycle_manual": 60.0,
            }
        )
        env["quality.point"].create(
            {
                "sequence": 10,
                "title": "Visual Check",
                "operation_id": op.id,
                "test_type_id": env.ref("mrp_workorder.test_type_instructions").id,
            }
        )
        bom_drawer = env["mrp.bom"].create(
            {
                "product_tmpl_id": drawer.product_tmpl_id.id,
                "product_id": drawer.id,
                "product_qty": 1.0,
                "company_id": company.id,
            }
        )
        # Ensure the operation type auto-closes orders (Produce footer rule R16).
        mrp_pt = env["stock.picking.type"].search(
            [("code", "=", "mrp_operation"), ("company_id", "=", company.id)], limit=1
        )
        if mrp_pt:
            mrp_pt.auto_close_production = True
        mo_with_wo = env["mrp.production"].create(
            {
                "product_id": table.id,
                "product_qty": 1.0,
                "bom_id": bom_table.id,
                "company_id": company.id,
            }
        )
        mo_with_wo.action_confirm()
        mo_no_wo = env["mrp.production"].create(
            {
                "product_id": drawer.id,
                "product_qty": 5.0,
                "bom_id": bom_drawer.id,
                "company_id": company.id,
            }
        )
        mo_no_wo.action_confirm()
        mo_with_wo.workorder_ids.write({"employee_assigned_ids": [Command.link(emp.id)]})
        env.flush_all()

    def _shoot(
        self, filename, ready_js, page="/odoo/shop-floor", scheme="light", viewport="desktop"
    ):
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
                    page,
                    code,
                    login="admin",
                    cookies={"cids": str(self.company.id), "color_scheme": scheme},
                    timeout=120,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def test_S2_produce_footer_only_without_work_orders(self):
        """S2: Overview card with a work order shows no Produce; the no-WO card shows Produce."""
        code = CHECK_PRODUCE_FOOTER_JS.replace("__WAIT_FOR__", WAIT_FOR)
        self.browser_js("/odoo/shop-floor", code, login="admin", timeout=120)

    def test_S2_shop_floor_screenshots(self):
        """S2: Overview, search dropdown (desktop/mobile/dark) and Manufacturing Settings."""
        overview_ready = """
await openShopFloor();
await sleep(600);
"""
        self._shoot("03-shop-floor-overview-produce.png", overview_ready)
        self._shoot("03-shop-floor-overview-produce.mobile.png", overview_ready, viewport="mobile")

        search_ready = """
await openShopFloor();
await sleep(600);
const box = document.querySelector('.o_sf_search_box');
box.click();
await until(() => document.querySelector('.o_sf_search_dropdown'), 'search dropdown');
await sleep(400);
"""
        self._shoot("04-shop-floor-search-menu.png", search_ready)
        self._shoot("04-shop-floor-search-menu.mobile.png", search_ready, viewport="mobile")
        if self.has_theme:
            self._shoot("04-shop-floor-search-menu-dark.png", search_ready, scheme="dark")

        settings_ready = """
await until(() => document.querySelector('.o_form_view'), 'settings form');
const demoLink = [...document.querySelectorAll('button')].find(
    (b) => (b.textContent || '').includes('Print Shop Floor demo sheet')
);
if (demoLink) {
    const box = demoLink.getBoundingClientRect();
    window.scrollTo(0, Math.max(0, box.top + window.scrollY - 200));
}
await sleep(400);
"""
        self._shoot(
            "05-manufacturing-settings-demo-sheet.png",
            settings_ready,
            page="/odoo/action-mrp.action_mrp_configuration",
        )
