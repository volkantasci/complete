# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteWorksheet(TransactionCase):
    def test_worksheet_template_validation_sign_and_report(self):
        tmpl = self.env["complete.worksheet.template"].create(
            {
                "name": "HVAC Site Commissioning",
                "code": "HVAC-01",
                "target_domain": "maintenance",
                "question_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "name": "Compressor pressure (bar)",
                            "field_type": "number",
                            "required": True,
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "name": "Safety inspection notes",
                            "field_type": "text",
                            "required": True,
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 30,
                            "name": "Leak test passed",
                            "field_type": "boolean",
                            "required": False,
                        }
                    ),
                ],
            }
        )
        maint = self.env["maintenance.request"].create(
            {
                "name": "Chiller Annual Inspection",
                "complete_worksheet_template_id": tmpl.id,
            }
        )
        entry = self.env["complete.worksheet.entry"].create(
            {
                "template_id": tmpl.id,
                "maintenance_request_id": maint.id,
            }
        )
        self.assertEqual(len(entry.answer_ids), 3)
        self.assertEqual(maint.worksheet_count, 1)

        # Completing before answering required text field raises UserError
        with self.assertRaises(UserError):
            entry.action_complete()

        text_ans = entry.answer_ids.filtered(lambda a: a.field_type == "text")
        num_ans = entry.answer_ids.filtered(lambda a: a.field_type == "number")
        bool_ans = entry.answer_ids.filtered(lambda a: a.field_type == "boolean")
        text_ans.value_text = "All pressure valves verified nominal"
        num_ans.value_number = 12.4
        bool_ans.value_boolean = True

        entry.action_complete()
        self.assertEqual(entry.state, "completed")
        entry.action_sign(signed_by="Facility Director")
        self.assertEqual(entry.state, "signed")
        self.assertEqual(entry.signed_by, "Facility Director")

        # Verify QWeb HTML rendering succeeds
        self.env.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "complete_worksheet.report_worksheet_entry_doc", entry.ids
        )
        self.assertIn("HVAC Site Commissioning", html.decode())
        self.assertIn("All pressure valves verified nominal", html.decode())
