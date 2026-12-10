# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsFleet(TransactionCase):
    def test_fleet_folders_centralization_and_link_action(self):
        fleet_root = self.env.ref("documents_fleet.document_fleet_folder")
        self.assertEqual(fleet_root.access_internal, "view")
        self.assertEqual(fleet_root.access_via_link, "none")
        for sub_xmlid in (
            "documents_fleet.document_vehicle_folder",
            "documents_fleet.document_driver_folder",
            "documents_fleet.document_maintenance_repair_folder",
        ):
            self.assertEqual(self.env.ref(sub_xmlid).folder_id, fleet_root)

        brand = self.env["fleet.vehicle.model.brand"].create({"name": "NordicMotor"})
        vmodel = self.env["fleet.vehicle.model"].create({"name": "CargoEV", "brand_id": brand.id})
        vehicle = self.env["fleet.vehicle"].create(
            {"model_id": vmodel.id, "license_plate": "E2-904-EV"}
        )
        att = self.env["ir.attachment"].create(
            {
                "name": "registration_card.pdf",
                "type": "binary",
                "raw": b"%PDF-1.4\n%%EOF\n",
                "mimetype": "application/pdf",
                "res_model": "fleet.vehicle",
                "res_id": vehicle.id,
            }
        )
        doc = self.env["documents.document"].search([("attachment_id", "=", att.id)], limit=1)
        self.assertTrue(doc)
        self.assertEqual(doc.folder_id, fleet_root)
        vehicle.invalidate_recordset(["document_count"])
        self.assertEqual(vehicle.document_count, 1)

        standalone = self.env["documents.document"].create(
            {"name": "parking_notice.pdf", "type": "binary", "folder_id": fleet_root.id}
        )
        link_act = self.env.ref("documents_fleet.ir_actions_server_link_to_vehicle")
        self.assertIn(link_act, fleet_root.pinned_action_ids)
        wiz_action = standalone.action_execute_embedded_action(link_act.id)
        self.assertEqual(wiz_action["res_model"], "documents.link_to_record_wizard")
        model_rec = self.env["ir.model"].browse(wiz_action["context"]["default_model_id"])
        self.assertEqual(model_rec.model, "fleet.vehicle")
        standalone.action_link_to_record("fleet.vehicle", vehicle.id)
        self.assertEqual(standalone.res_model, "fleet.vehicle")
        self.assertEqual(standalone.res_id, vehicle.id)

        self.env.company.write({"documents_fleet_settings": False, "documents_fleet_folder": False})
        self.env.company.write({"documents_fleet_settings": True})
        self.assertEqual(self.env.company.documents_fleet_folder, fleet_root)
