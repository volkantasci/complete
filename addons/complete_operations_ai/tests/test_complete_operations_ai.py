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
        qc_test = self.env["qc.test"].create({"name": "Diameter Test"})
        question = self.env["qc.test.question"].create(
            {
                "name": "Outer Diameter",
                "test": qc_test.id,
                "type": "quantitative",
                "min_value": 9.95,
                "max_value": 10.05,
                "uom_id": self.env.ref("uom.product_uom_unit").id,
            }
        )
        inspection = self.env["qc.inspection"].create(
            {"object_id": f"product.product,{product.id}", "test": qc_test.id}
        )
        uom_unit = self.env.ref("uom.product_uom_unit")
        self.env["qc.inspection.line"].create(
            {
                "inspection_id": inspection.id,
                "name": question.name,
                "test_line": question.id,
                "question_type": "quantitative",
                "min_value": 9.95,
                "max_value": 10.05,
                "quantitative_value": 10.18,
                "uom_id": uom_unit.id,
                "test_uom_id": uom_unit.id,
            }
        )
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
            inspection.action_ai_analyze_quality()

        self.assertEqual(inspection.ai_root_cause_hint, "Lathe insert tool wear offset drift")
        self.assertIn("Quarantine lot", inspection.ai_capa_plan)
        self.assertTrue(inspection.ai_last_analyzed_at)

        mo = self.env["mrp.production"].create({"product_id": product.id, "product_qty": 1.0})
        mo_act = mo.action_ai_open_assistant()
        self.assertEqual(mo_act["context"]["default_res_model"], "mrp.production")
        self.assertEqual(mo_act["context"]["default_res_id"], mo.id)
