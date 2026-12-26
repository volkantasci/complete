# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand browser screenshots of the 046 S3 quality surfaces (skipped unless QUALITY_SCREENS).

Run on a database where ``quality_control`` (and ``quality_control_worksheet`` for the
complete control-point form) are installed, with the screenshots folder mounted::

    podman compose -f docker/compose.yaml run --rm -e QUALITY_SCREENS=1 \
        -v ./.cache/quality_screens:/mnt/shots odoo \
        odoo -d <db> -i quality_control,quality_control_worksheet --test-tags quality_screens \
        --screenshots /mnt/shots --stop-after-init

Screens: 10 the control-points list (desktop + mobile), 11 the control-point form,
12 the quality checks list (desktop + mobile).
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

FLAG = "QUALITY_SCREENS"
MARK = "QUALITY_SHOT "

POINTS_URL = '/odoo/action-quality_control.quality_point_action'
CHECKS_URL = '/odoo/action-quality_control.quality_check_action_main'

READY_JS = '''
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
        try { if (pred()) return; } catch (e) { /* not ready */ }
        await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
};
'''

SHOT_JS = '''
(async () => {
    __READY__
    await sleep(900);
    console.log(__MARK__);
    await sleep(1400);
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
'''


@tagged("-standard", "quality_screens", "post_install", "-at_install")
class TestQualityScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US", "tour_enabled": False})
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        team = env["quality.alert.team"].search([], limit=1) or env["quality.alert.team"].create(
            {"name": "Quality Team"}
        )
        in_type = env.ref("stock.picking_type_in")
        tt_pf = env.ref("quality.test_type_passfail")
        tt_measure = env.ref("quality.test_type_measure")
        tt_pic = env.ref("quality.test_type_picture")
        tt_inst = env.ref("quality.test_type_instructions")
        products = env["product.product"].create(
            [
                {"name": "Precision Bracket", "type": "consu", "is_storable": True},
                {"name": "Steel Bearing", "type": "consu", "is_storable": True},
                {"name": "Hydraulic Valve", "type": "consu", "is_storable": True},
                {"name": "Rubber Gasket", "type": "consu", "is_storable": True},
            ]
        )
        point_vals = [
            {"title": "Check Dimensions", "measure_on": "product", "test_type_id": tt_measure.id,
             "norm": 12.5, "norm_unit": "mm", "tolerance_min": 12.0, "tolerance_max": 13.0,
             "product_ids": [Command.set([products[0].id])]},
            {"title": "Visual Inspection", "measure_on": "operation", "test_type_id": tt_pf.id,
             "product_ids": [Command.set([products[1].id])]},
            {"title": "Packaging Check", "measure_on": "move_line", "test_type_id": tt_pic.id,
             "product_ids": [Command.set([products[2].id])]},
            {"title": "Label Check", "measure_on": "product", "test_type_id": tt_inst.id,
             "product_ids": [Command.set([products[3].id])]},
        ]
        cls.points = env['quality.point']
        for sequence, vals in enumerate(point_vals, start=1):
            cls.points |= env['quality.point'].create({
                "sequence": sequence * 10,
                "apply_to": "products",
                "picking_type_ids": [Command.set([in_type.id])],
                "measure_frequency_type": "all",
                "team_id": team.id,
                **vals,
            })
        cls.show_point = cls.points[0]
        cls.show_point.write({"note": "<p>Measure the bracket width and record the value.</p>",
                              "failure_message": "<p>Report the lot and quarantine the batch.</p>",
                              "reason": "Critical dimension for assembly fit."})

        def check(point, product, **vals):
            return env['quality.check'].create({
                "point_id": point.id,
                "title": point.title,
                "team_id": team.id,
                "product_id": product.id,
                "test_type_id": point.test_type_id.id,
                "measure_on": point.measure_on,
                "norm_unit": point.norm_unit,
                **vals,
            })

        passed = check(cls.points[0], products[0], measure=12.6)
        passed.do_pass()
        failed = check(cls.points[1], products[1], additional_note='Edge chipped on two units')
        failed.do_fail()
        check(cls.points[2], products[2])
        check(cls.points[3], products[3])
        check(cls.points[0], products[0])

    def _shoot(self, filename, url, ready_js, scheme="light", viewport="desktop"):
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
            SHOT_JS.replace("__READY__", READY_JS + ready_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        try:
            with mock.patch.object(ChromeBrowser, '_handle_console', handle):
                self.browser_js(
                    url,
                    code,
                    login="admin",
                    cookies={"cids": str(self.env.company.id), "color_scheme": scheme},
                    timeout=120,
                )
        finally:
            self.browser_size = old_size
        self.assertTrue((folder / filename).exists(), filename)

    def test_10_control_points_list(self):
        ready = '''
await until(() => document.querySelectorAll('.o_list_view .o_data_row').length >= 4,
    'control point rows');
const headers = [...document.querySelectorAll('.o_list_view thead th')]
    .map((th) => (th.textContent || '').trim());
if (!headers.includes('Reference') || !headers.includes('Title')) {
    throw new Error('unexpected control points headers: ' + headers.join(','));
}
'''
        self._shoot("10-quality-points-list.png", POINTS_URL, ready)
        self._shoot("10-quality-points-list.mobile.png", POINTS_URL, ready, viewport="mobile")

    def test_11_control_point_form(self):
        ready = '''
await until(() => document.querySelector('.o_form_view .oe_title'), 'control point form');
const visibleSequence = [...document.querySelectorAll('.o_form_view [name="sequence"]')]
    .some((el) => el.offsetParent !== null);
if (visibleSequence) throw new Error('the sequence field must stay hidden');
'''
        self._shoot(
            "11-quality-point-form.png",
            f"{POINTS_URL}/{self.show_point.id}",
            ready,
        )

    def test_12_quality_checks_list(self):
        ready = '''
await until(() => document.querySelectorAll('.o_list_view .o_data_row').length >= 4
    || document.querySelectorAll('.o_kanban_record').length >= 4, 'quality check rows');
'''
        self._shoot("12-quality-checks-list.png", CHECKS_URL, ready)
        self._shoot("12-quality-checks-list.mobile.png", CHECKS_URL, ready, viewport="mobile")
