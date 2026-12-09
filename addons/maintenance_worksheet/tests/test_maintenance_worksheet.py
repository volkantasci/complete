# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceWorksheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Plant Branch B"})
        cls.equipment = cls.env["maintenance.equipment"].create(
            {"name": "CNC Spindle 04", "company_id": cls.company_a.id}
        )
        cls.equipment_b = cls.env["maintenance.equipment"].create(
            {"name": "Hydraulic Press 09", "company_id": cls.company_b.id}
        )
        cls.template = cls.env["worksheet.template"].create(
            {
                "name": "Quarterly Spindle Service",
                "res_model": "maintenance.request",
                "worksheet_properties_definition": [
                    {"name": "sec_main", "type": "separator", "string": "Diagnostics"},
                    {
                        "name": "temp_c",
                        "type": "float",
                        "string": "Peak Temperature",
                        "suffix": "C",
                    },
                    {"name": "aligned", "type": "boolean", "string": "Axis Aligned"},
                    {"name": "remarks", "type": "text", "string": "Service Summary"},
                    {"name": "sig", "type": "signature", "string": "Signature"},
                ],
            }
        )

    def test_a16_company_restriction_blocked_by_maintenance_request(self):
        team_b = self.env["maintenance.team"].create(
            {"name": "Plant B Team", "company_id": self.company_b.id}
        )
        req_b = self.env["maintenance.request"].create(
            {
                "name": "Press Seal Overhaul",
                "equipment_id": self.equipment_b.id,
                "maintenance_team_id": team_b.id,
                "company_id": self.company_b.id,
                "worksheet_template_id": self.template.id,
            }
        )
        self.assertEqual(self.template.worksheet_count, 1)
        with self.assertRaises(UserError):
            self.template.write({"company_id": self.company_a.id})
        req_b.unlink()

    def test_a18_report_render_and_template_acls(self):
        req = self.env["maintenance.request"].create(
            {
                "name": "Spindle Vibration Audit",
                "equipment_id": self.equipment.id,
                "company_id": self.company_a.id,
                "worksheet_template_id": self.template.id,
                "worksheet_properties": {
                    "temp_c": 41.256,
                    "aligned": True,
                    "remarks": "Runout checked within spec.",
                    "sig": (
                        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
                        "nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
                    ),
                },
            }
        )
        self.env.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "maintenance_worksheet.maintenance_worksheet", req.ids
        )
        rendered = html.decode()
        self.assertIn("Spindle Vibration Audit", rendered)
        self.assertIn("41.26", rendered)
        self.assertIn("Runout checked within spec.", rendered)

        basic_user = self.env["res.users"].create(
            {
                "name": "Floor Technician",
                "login": "maint_ws_tech_test",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        mgr_user = self.env["res.users"].create(
            {
                "name": "Maintenance Lead",
                "login": "maint_ws_mgr_test",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("maintenance.group_equipment_manager").id,
                        ]
                    )
                ],
            }
        )
        self.assertEqual(self.template.with_user(basic_user).name, "Quarterly Spindle Service")
        with self.assertRaises(AccessError):
            self.template.with_user(basic_user).write({"name": "Blocked Edit"})
        with self.assertRaises(AccessError):
            self.template.with_user(basic_user).unlink()

        tpl = (
            self.env["worksheet.template"]
            .with_user(mgr_user)
            .create({"name": "Compressor Checklist", "res_model": "maintenance.request"})
        )
        tpl.with_user(mgr_user).write({"name": "Compressor Checklist v2"})
        tpl.with_user(mgr_user).unlink()
