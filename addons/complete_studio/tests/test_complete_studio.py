# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import zipfile

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteStudio(TransactionCase):
    def test_custom_app_publish_crud_export_and_rollback(self):
        app = self.env["complete.studio.app"].create(
            {
                "name": "Vehicle Inspection",
                "technical_slug": "vehicle_check",
                "use_chatter": True,
                "field_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "label": "Plate Number",
                            "slug": "plate",
                            "ttype": "char",
                            "required": True,
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "label": "Status",
                            "slug": "status",
                            "ttype": "selection",
                            "selection_options": "pass:Passed, fail:Failed",
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 30,
                            "label": "Inspector",
                            "slug": "inspector_id",
                            "ttype": "many2one",
                            "relation_model": "res.partner",
                        }
                    ),
                ],
            }
        )
        self.assertEqual(app.model_technical_name, "x_vehicle_check")
        app.action_publish()
        self.assertEqual(app.state, "published")
        self.assertTrue(app.ir_model_id)
        self.assertTrue(app.menu_id)
        self.assertIn("x_vehicle_check", self.env)

        # Create a live record in the dynamically published model!
        partner = self.env["res.partner"].create({"name": "Chief Inspector"})
        rec = self.env["x_vehicle_check"].create(
            {
                "x_name": "Check #001",
                "x_plate": "34 ABC 123",
                "x_status": "pass",
                "x_inspector_id": partner.id,
            }
        )
        self.assertEqual(rec.x_plate, "34 ABC 123")
        self.assertEqual(rec.x_inspector_id, partner)

        # Export installable Odoo 20 addon ZIP
        app.action_export_addon_zip()
        self.assertEqual(app.export_filename, "studio_vehicle_check.zip")
        zip_bytes = app.export_zip.content
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("studio_vehicle_check/__manifest__.py", names)
            self.assertIn("studio_vehicle_check/models/studio_vehicle_check.py", names)
            self.assertIn("studio_vehicle_check/views/app_views.xml", names)
            self.assertIn("studio_vehicle_check/security/ir.access.csv", names)

        # Clean rollback unpublishes generated metadata
        app.action_unpublish()
        self.assertEqual(app.state, "draft")
        self.assertFalse(app.ir_model_id)

    def test_existing_model_extension_and_automation_rule(self):
        partner_model = self.env["ir.model"]._get("res.partner")
        ext = self.env["complete.studio.extension"].create(
            {
                "name": "Partner Loyalty Tier",
                "model_id": partner_model.id,
                "anchor_xpath": "//notebook",
                "anchor_position": "inside",
                "section_title": "Loyalty Program",
                "field_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "label": "Loyalty Code",
                            "slug": "loyalty_code",
                            "ttype": "char",
                        }
                    ),
                ],
            }
        )
        ext.action_apply()
        self.assertEqual(ext.state, "applied")
        self.assertTrue(ext.generated_form_view_id)
        self.assertIn("x_loyalty_code", self.env["res.partner"]._fields)

        # Deploy live automation rule populating x_loyalty_code on partner creation
        ir_fld = ext.field_ids[0].ir_field_id
        auto = self.env["complete.studio.automation"].create(
            {
                "name": "Default Partner Loyalty Code",
                "model_id": partner_model.id,
                "trigger": "on_create",
                "filter_domain": "[('name', '=', 'Auto Loyalty Customer')]",
                "action_kind": "update_field",
                "target_field_id": ir_fld.id,
                "target_value": "GOLD-2026",
            }
        )
        auto.action_deploy()
        self.assertEqual(auto.state, "active")
        self.assertTrue(auto.automation_id)

        new_partner = self.env["res.partner"].create({"name": "Auto Loyalty Customer"})
        self.assertEqual(new_partner.x_loyalty_code, "GOLD-2026")

        # Clean disable & revert
        auto.action_disable()
        self.assertEqual(auto.state, "draft")
        ext.action_revert()
        self.assertEqual(ext.state, "draft")
        self.assertFalse(ext.generated_form_view_id)
