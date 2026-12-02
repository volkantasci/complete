# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityWorkflow(TransactionCase):
    def setUp(self):
        super().setUp()
        self.team = self.env["quality.alert.team"].create({"name": "Receiving QA", "color": 10})
        self.product = self.env["product.product"].create(
            {"name": "Precision Bracket", "type": "consu", "is_storable": True}
        )
        self.picking_type_in = self.env.ref("stock.picking_type_in")
        self.supplier_loc = self.env.ref("stock.stock_location_suppliers")
        self.stock_loc = self.env.ref("stock.stock_location_stock")
        self.measure_type = self.env.ref("quality.test_type_measure")
        self.picture_type = self.env.ref("quality.test_type_picture")
        self.qcp = self.env["quality.point"].create(
            {
                "title": "Bracket Thickness",
                "apply_to": "products",
                "product_ids": [Command.set([self.product.id])],
                "picking_type_ids": [Command.set([self.picking_type_in.id])],
                "measure_on": "product",
                "measure_frequency_type": "all",
                "test_type_id": self.measure_type.id,
                "norm": 12.50,
                "norm_unit": "mm",
                "tolerance_min": 12.00,
                "tolerance_max": 13.00,
                "team_id": self.team.id,
                "failure_message": "<p>Quarantine failed brackets.</p>",
            }
        )

    def _make_confirmed_receipt(self, qty=4.0):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type_in.id,
                "location_id": self.supplier_loc.id,
                "location_dest_id": self.stock_loc.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "uom_id": self.product.uom_id.id,
                            "location_id": self.supplier_loc.id,
                            "location_dest_id": self.stock_loc.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        for ml in picking.move_line_ids:
            ml.quantity = qty
        return picking

    def test_a3_check_generation_measure_spc_and_gating(self):
        picking = self._make_confirmed_receipt(qty=5.0)
        self.assertEqual(len(picking.quality_check_ids), 1)
        chk1 = picking.quality_check_ids
        self.assertEqual(chk1.quality_state, "none")
        self.assertTrue(picking.quality_check_todo)
        self.assertEqual(picking.validate_button_style, "secondary")

        # Non-manager warehouse/quality user is blocked from validating while check is pending
        stock_user = self.env["res.users"].create(
            {
                "name": "Warehouse Operator",
                "login": "wh_operator_qa_test",
                "email": "wh_operator_qa_test@example.com",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("stock.group_stock_user").id,
                            self.env.ref("quality.group_quality_user").id,
                        ]
                    )
                ],
            }
        )
        with self.assertRaises(UserError):
            picking.with_user(stock_user).button_validate()

        # Out-of-tolerance measurement fails and returns failure popup wizard
        chk1.measure = 11.40
        act = chk1.do_measure()
        self.assertEqual(chk1.quality_state, "fail")
        self.assertEqual(chk1.measure_success, "fail")
        self.assertEqual(act["res_model"], "quality.check.wizard")
        wiz = self.env["quality.check.wizard"].browse(act["res_id"])
        self.assertIn("11.40", wiz.warning_message)
        self.assertIn("Quarantine failed brackets", wiz.failure_message)

        # Second check within bounds passes
        chk2 = self.env["quality.check"].create(
            {
                "point_id": self.qcp.id,
                "product_id": self.product.id,
                "team_id": self.team.id,
                "measure": 12.60,
            }
        )
        chk2.do_measure()
        self.assertEqual(chk2.quality_state, "pass")
        self.assertEqual(chk2.measure_success, "pass")

        # Verify Welford AVG & sample STD (Bessel N - 1) on Control Point
        self.qcp.invalidate_recordset(["average", "standard_deviation", "check_count"])
        self.assertEqual(self.qcp.check_count, 2)
        self.assertAlmostEqual(self.qcp.average, 12.00, places=2)
        expected_std = math.sqrt(((11.40 - 12.00) ** 2 + (12.60 - 12.00) ** 2) / 1.0)
        self.assertAlmostEqual(self.qcp.standard_deviation, expected_std, places=2)

        # Quality Manager can bypass pending check validation on a fresh receipt
        picking2 = self._make_confirmed_receipt(qty=2.0)
        self.assertTrue(picking2.quality_check_todo)
        picking2.button_validate()
        self.assertEqual(picking2.state, "done")

    def test_a4_picture_guard_and_alert_close_date(self):
        pic_check = self.env["quality.check"].create(
            {
                "title": "Photo Check",
                "product_id": self.product.id,
                "team_id": self.team.id,
                "test_type_id": self.picture_type.id,
            }
        )
        with self.assertRaises(UserError):
            pic_check.do_pass()

        alert_act = pic_check.do_alert()
        alert = self.env["quality.alert"].browse(alert_act["res_id"])
        self.assertEqual(alert.check_id, pic_check)
        self.assertFalse(alert.date_close)

        solved = self.env.ref("quality.quality_alert_stage_3")
        self.assertTrue(solved.done)
        alert.stage_id = solved
        self.assertTrue(alert.date_close)
