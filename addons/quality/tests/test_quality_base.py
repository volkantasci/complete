# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityBase(TransactionCase):
    def test_team_counters_and_alias_creation(self):
        team = self.env["quality.alert.team"].create({"name": "Lab Team", "color": 3})
        prod = self.env["product.product"].create({"name": "Sensor Unit"})
        chk = self.env["quality.check"].create(
            {"title": "Calibration Check", "product_id": prod.id, "team_id": team.id}
        )
        alrt = self.env["quality.alert"].create(
            {"title": "Calibration Drift", "product_id": prod.id, "team_id": team.id}
        )
        team.invalidate_recordset(["alert_count", "check_count"])
        self.assertEqual(team.check_count, 1)
        self.assertEqual(team.alert_count, 1)

        chk.do_pass()
        self.assertEqual(chk.quality_rate, 100.0)
        solved = self.env.ref("quality.quality_alert_stage_3")
        alrt.stage_id = solved
        team.invalidate_recordset(["alert_count", "check_count"])
        self.assertEqual(team.check_count, 0)
        self.assertEqual(team.alert_count, 0)

    def test_point_frequency_and_spreadsheet_autovacuum(self):
        pt = self.env["quality.point"].create(
            {
                "title": "On-Demand Audit",
                "picking_type_ids": [Command.set([self.env.ref("stock.picking_type_in").id])],
                "measure_frequency_type": "on_demand",
            }
        )
        self.assertFalse(pt.check_execute_now())
        pt.measure_frequency_type = "all"
        self.assertTrue(pt.check_execute_now())

        tpl = self.env["quality.spreadsheet.template"].create(
            {"name": "Torque Sheet", "check_cell": "B4"}
        )
        chk = self.env["quality.check"].create(
            {
                "title": "Torque Verification",
                "test_type_id": self.env.ref("quality.test_type_spreadsheet").id,
                "spreadsheet_template_id": tpl.id,
            }
        )
        act = chk.action_open_spreadsheet()
        self.assertEqual(act["res_model"], "quality.check.spreadsheet")
        self.assertTrue(chk.spreadsheet_id)
        self.assertEqual(chk.spreadsheet_id.check_cell, "B4")

        # Inbound mail creates alert via alias mixin
        msg_alert = self.env["quality.alert"].message_new(
            {"subject": "Cracked Housing", "body": "<p>Found during unpacking.</p>"},
            custom_values={"team_id": pt.team_id.id},
        )
        self.assertEqual(msg_alert.title, "Cracked Housing")
        self.assertTrue(msg_alert.name.startswith("QA"))

        # Picture guard raises without binary image
        pic = self.env["quality.check"].create(
            {
                "title": "Visual Photo",
                "test_type_id": self.env.ref("quality.test_type_picture").id,
            }
        )
        with self.assertRaises(UserError):
            pic.do_pass()
