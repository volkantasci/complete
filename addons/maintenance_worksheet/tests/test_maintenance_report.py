# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceWorksheetAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env["worksheet.template"].create({
            "name": "Access Checked Worksheet",
            "res_model": "maintenance.request",
            "worksheet_properties_definition": [
                {"name": "notes", "type": "text", "string": "Service Notes"},
            ],
        })
        cls.technician = cls.env["res.users"].create({
            "name": "Maintenance Technician A21",
            "login": "maint_ws_tech_a21",
            "email": "maint_ws_tech_a21@example.com",
            "group_ids": [Command.set([cls.env.ref("base.group_user").id])],
        })
        cls.request = cls.env["maintenance.request"].create({
            "name": "Worksheet Access Audit",
            "company_id": cls.env.company.id,
            "owner_user_id": cls.technician.id,
            "worksheet_template_id": cls.template.id,
            "worksheet_properties": {"notes": "Confidential calibration note"},
        })
        # The technician is an authorised follower/reader of the request. Some
        # installed bridges recompute owner_user_id, so subscribe explicitly.
        cls.request.message_subscribe(partner_ids=[cls.technician.partner_id.id])
        cls.portal_user = cls.env["res.users"].create({
            "name": "Portal Worksheet Visitor",
            "login": "maint_ws_portal_access_test",
            "email": "maint_ws_portal@example.com",
            "group_ids": [Command.set([cls.env.ref("base.group_portal").id])],
        })

    def test_a21_report_requires_read_access(self):
        # Portal user without read access gets the standard access error and
        # no request or worksheet content is revealed.
        with self.assertRaises(AccessError) as caught:
            self.env["ir.actions.report"].with_user(self.portal_user)._render_qweb_html(
                "maintenance_worksheet.maintenance_worksheet", self.request.ids
            )
        self.assertNotIn("Worksheet Access Audit", str(caught.exception))
        self.assertNotIn("Confidential calibration note", str(caught.exception))

        # Authorised internal user who can read the request renders as before.
        html_user, _ = self.env["ir.actions.report"].with_user(
            self.technician
        )._render_qweb_html(
            "maintenance_worksheet.maintenance_worksheet", self.request.ids
        )
        rendered_user = html_user.decode()
        self.assertIn("Worksheet Access Audit", rendered_user)
        self.assertIn("Confidential calibration note", rendered_user)

        # Superuser render keeps the baseline heading and worksheet block.
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "maintenance_worksheet.maintenance_worksheet", self.request.ids
        )
        rendered = html.decode()
        self.assertIn("Worksheet Access Audit", rendered)
        self.assertIn("Confidential calibration note", rendered)
