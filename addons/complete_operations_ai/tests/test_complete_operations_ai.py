# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteOperationsAi(TransactionCase):
    def test_maintenance_ai_diagnose_and_assistant(self):
        equipment = self.env["maintenance.equipment"].create(
            {"name": "Spindle Press #4", "model": "SP-400", "serial_no": "SN-4401"}
        )
        self.env["maintenance.request"].create(
            {"name": "Bearing noise check", "equipment_id": equipment.id}
        )
        request = self.env["maintenance.request"].create(
            {
                "name": "Spindle overheating under load",
                "equipment_id": equipment.id,
                "description": "<p>Temperature rises above 85C after 20 minutes.</p>",
            }
        )
        fake_payload = {
            "content": json.dumps(
                {
                    "summary": "Thermal rise correlates with prior bearing wear.",
                    "probable_cause": "Degraded spindle bearing lubrication",
                    "recommended_steps": "1. Inspect grease line\n2. Measure runout",
                    "spare_parts_hint": "Angular contact bearing set, shaft seal",
                }
            )
        }
        with patch.object(
            type(self.env["complete.ai.gateway"]),
            "olg_chat",
            return_value=fake_payload,
        ) as mock_chat:
            request.action_ai_diagnose()

        mock_chat.assert_called_once()
        self.assertEqual(request.ai_probable_cause, "Degraded spindle bearing lubrication")
        self.assertIn("bearing", request.ai_diagnostic_summary.lower())
        self.assertIn("Inspect grease line", request.ai_recommended_steps)
        self.assertTrue(request.ai_last_diagnosed_at)
        self.assertTrue(request.message_ids)

        act = request.action_ai_open_assistant()
        self.assertEqual(act["res_model"], "complete.ai.assistant.wizard")
        self.assertEqual(act["context"]["default_res_model"], "maintenance.request")
        self.assertEqual(act["context"]["default_res_id"], request.id)

    def test_quality_ai_capa_and_mrp_assistant(self):
        product = self.env["product.product"].create({"name": "Precision Shaft"})
        point = self.env["quality.point"].create(
            {
                "title": "Outer Diameter",
                "picking_type_ids": [(6, 0, [self.env.ref("stock.picking_type_in").id])],
                "test_type_id": self.env.ref("quality.test_type_measure").id,
                "norm": 10.0,
                "norm_unit": "mm",
                "tolerance_min": 9.95,
                "tolerance_max": 10.05,
            }
        )
        check = self.env["quality.check"].create(
            {
                "point_id": point.id,
                "product_id": product.id,
                "measure": 10.18,
            }
        )
        check.do_measure()
        fake_capa = {
            "content": json.dumps(
                {
                    "summary": "Outer diameter exceeded upper tolerance by 0.13mm.",
                    "root_cause": "Lathe insert tool wear offset drift",
                    "capa_plan": "Quarantine lot, replace carbide insert, recalibrate offset.",
                }
            )
        }
        with patch.object(
            type(self.env["complete.ai.gateway"]),
            "olg_chat",
            return_value=fake_capa,
        ):
            check.action_ai_analyze_quality()

        self.assertEqual(check.ai_root_cause_hint, "Lathe insert tool wear offset drift")
        self.assertIn("Quarantine lot", check.ai_capa_plan)
        self.assertTrue(check.ai_last_analyzed_at)

        mo = self.env["mrp.production"].create({"product_id": product.id, "product_qty": 1.0})
        mo_act = mo.action_ai_open_assistant()
        self.assertEqual(mo_act["context"]["default_res_model"], "mrp.production")
        self.assertEqual(mo_act["context"]["default_res_id"], mo.id)
