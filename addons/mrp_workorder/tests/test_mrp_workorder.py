# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMrpWorkorderShopFloor(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.finished = cls.env["product.product"].create({
            "name": "Shop Floor Turbine",
            "is_storable": True,
        })
        cls.component = cls.env["product.product"].create({
            "name": "Steel Blade",
            "is_storable": True,
        })
        cls.workcenter = cls.env["mrp.workcenter"].create({
            "name": "CNC Cell 01",
            "code": "CNC-01",
        })
        cls.bom = cls.env["mrp.bom"].create({
            "product_tmpl_id": cls.finished.product_tmpl_id.id,
            "product_qty": 1.0,
            "bom_line_ids": [
                Command.create({"product_id": cls.component.id, "product_qty": 2.0}),
            ],
            "operation_ids": [
                Command.create({
                    "name": "Precision Milling",
                    "workcenter_id": cls.workcenter.id,
                    "time_cycle_manual": 30.0,
                    "complete_step_template_ids": [
                        Command.create({
                            "sequence": 10,
                            "title": "Verify Fixture Clamp",
                            "step_type": "passfail",
                        }),
                        Command.create({
                            "sequence": 20,
                            "title": "Measure Shaft Diameter (mm)",
                            "step_type": "measure",
                            "norm_min": 9.9,
                            "norm_max": 10.1,
                        }),
                    ],
                }),
            ],
        })

    def test_module_replaces_enterprise_stub(self):
        mod = self.env["ir.module.module"].search([("name", "=", "mrp_workorder")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.to_buy)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)

    def test_shop_floor_lifecycle_with_tolerance_gate(self):
        mo = self.env["mrp.production"].create({
            "product_id": self.finished.id,
            "product_qty": 1.0,
            "bom_id": self.bom.id,
        })
        mo.action_confirm()
        self.assertEqual(len(mo.workorder_ids), 1)
        wo = mo.workorder_ids[0]
        # BOM operation step templates automatically copied onto work order
        self.assertEqual(len(wo.complete_step_ids), 2)

        dash = self.env["mrp.workorder"].complete_shopfloor_dashboard(self.workcenter.id)
        self.assertTrue(any(card["id"] == wo.id for card in dash["workorders"]))

        # Start work order
        self.env["mrp.workorder"].complete_shopfloor_start(wo.id, self.workcenter.id)
        self.assertEqual(wo.state, "progress")

        # Complete pass/fail step and record out-of-tolerance measurement -> FAIL blocks finish
        step_clamp = wo.complete_step_ids.filtered(lambda s: s.step_type == "passfail")
        step_meas = wo.complete_step_ids.filtered(lambda s: s.step_type == "measure")
        self.env["mrp.workorder"].complete_shopfloor_step(step_clamp.id, "pass")
        self.assertEqual(step_clamp.result, "pass")

        bad = self.env["mrp.workorder"].complete_shopfloor_step(
            step_meas.id, "pass", measure_value=11.5
        )
        self.assertEqual(bad["result"], "fail")
        with self.assertRaises(UserError):
            self.env["mrp.workorder"].complete_shopfloor_finish(wo.id, self.workcenter.id)

        # Re-measure inside tolerance -> PASS -> finish succeeds
        good = self.env["mrp.workorder"].complete_shopfloor_step(
            step_meas.id, "pass", measure_value=10.02
        )
        self.assertEqual(good["result"], "pass")
        self.env["mrp.workorder"].complete_shopfloor_finish(wo.id, self.workcenter.id)
        self.assertEqual(wo.state, "done")


@tagged("post_install", "-at_install")
class TestMrpShopFloorUI(HttpCase):
    def test_shop_floor_kiosk_renders_in_chrome(self):
        self.browser_js(
            "/odoo/shop-floor",
            """
            (async () => {
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_complete_shopfloor .o_complete_shopfloor_tabs");
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )
