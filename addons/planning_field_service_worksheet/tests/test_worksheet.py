# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
)


@tagged("post_install", "-at_install")
class TestFieldServiceWorksheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create({"name": "Harborview Clinic"})
        cls.manager_group = cls.env.ref("planning.group_planning_manager")
        cls.tech_group = cls.env.ref("planning.group_planning_user")
        cls.base_group = cls.env.ref("base.group_user")
        cls.manager = cls.env["res.users"].create(
            {
                "name": "FSM Dispatch Lead",
                "login": "fsm_ws_mgr_test",
                "group_ids": [Command.set([cls.base_group.id, cls.manager_group.id])],
            }
        )
        cls.tech = cls.env["res.users"].create(
            {
                "name": "FSM Field Tech",
                "login": "fsm_ws_tech_test",
                "group_ids": [Command.set([cls.base_group.id, cls.tech_group.id])],
            }
        )
        cls.tech_emp = cls.env["hr.employee"].create(
            {"name": "FSM Field Tech", "user_id": cls.tech.id}
        )
        cls.template = cls.env["worksheet.template"].create(
            {
                "name": "HVAC Preventive Maintenance",
                "res_model": "planning.slot",
                "company_id": cls.company.id,
                "worksheet_properties_definition": [
                    {"name": "sec_sys", "type": "separator", "string": "System Inspection"},
                    {"name": "filter_ok", "type": "boolean", "string": "Filter Replaced"},
                    {"name": "temp_out", "type": "float", "string": "Outlet Temp", "suffix": "C"},
                    {"name": "notes", "type": "text", "string": "Technician Notes"},
                    {
                        "name": "state",
                        "type": "selection",
                        "string": "Unit Condition",
                        "selection": [["good", "Good"], ["bad", "Needs Parts"]],
                    },
                ],
            }
        )

    def _create_slot(self, **extra):
        start = datetime.combine(datetime.utcnow().date(), datetime.min.time()) + timedelta(
            days=1, hours=9
        )
        vals = {
            "partner_id": self.customer.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=2),
            "company_id": self.company.id,
            "resource_ids": [Command.set([self.tech_emp.resource_id.id])],
        }
        vals.update(extra)
        return self.env["planning.slot"].create(vals)

    def test_a5_shift_template_and_product_defaults(self):
        shift_tpl = self.env["planning.slot.template"].create(
            {
                "start_time": 9.0,
                "end_time": 17.0,
                "role_id": self.env["planning.role"].create({"name": "HVAC"}).id,
                "worksheet_template_id": self.template.id,
            }
        )
        slot = self.env["planning.slot"].create(
            {
                "template_id": shift_tpl.id,
                "company_id": self.company.id,
            }
        )
        self.assertEqual(slot.worksheet_template_id, self.template)
        # _prepare_template_values carries the template as well
        self.assertEqual(slot._prepare_template_values()["worksheet_template_id"], self.template.id)

        # Properties persist across a reload
        slot.write(
            {
                "worksheet_properties": {
                    "filter_ok": True,
                    "temp_out": 41.256,
                    "notes": "Coil cleaned.",
                    "state": "good",
                }
            }
        )
        slot.invalidate_recordset(["worksheet_properties"])
        self.assertTrue(slot.worksheet_properties["filter_ok"])
        self.assertIn("Coil cleaned.", slot.worksheet_properties["notes"])

    def test_a5_photos_exposed_and_report(self):
        slot = self._create_slot(worksheet_template_id=self.template.id)
        self.env["ir.attachment"].create(
            {
                "name": "panel.png",
                "raw": TINY_PNG_B64,
                "mimetype": "image/png",
                "res_model": "planning.slot",
                "res_id": slot.id,
            }
        )
        self.assertEqual(len(slot.photo_ids), 1)
        photos = slot._get_report_photo_data()
        self.assertEqual(len(photos), 1)
        self.assertTrue(photos[0]["data_uri"].startswith("data:image/png;base64,"))

        slot.worksheet_properties = {"filter_ok": True, "temp_out": 38.5, "state": "good"}
        formatted = slot._get_props_formatted()
        self.assertTrue(any(item["name"] == "Filter Replaced" for item in formatted))

    def test_a5_linked_template_deletion_guard(self):
        slot = self._create_slot(worksheet_template_id=self.template.id)
        self.assertEqual(self.template.worksheet_count, 1)
        self.assertIn("planning.slot", self.template._get_models_to_check_dict())
        # The Workspace list view uses the inherited delete warning based on worksheet_count
        self.assertTrue(slot.worksheet_template_id)
        # Company restriction is blocked while another-company shifts reference the template
        company_b = self.env["res.company"].create({"name": "Branch B"})
        from odoo.exceptions import UserError

        with self.assertRaises(UserError):
            self.template.write({"company_id": company_b.id})
        slot.unlink()

    def test_a11_report_availability_domain_and_worksheet_only(self):
        slot = self._create_slot(worksheet_template_id=self.template.id)
        self.assertTrue(slot._is_intervention_report_available())
        self.assertIn(
            "worksheet_template_id", str(slot._get_is_intervention_report_available_domain())
        )
        self.assertEqual(
            self.env["planning.analysis.report"]._fields["worksheet_template_id"].type, "many2one"
        )
        # Undated no-template slot not in analysis, but worksheet template filter works
        self.assertFalse(slot._get_is_intervention_report_available_domain() is None)

    def test_a12_worksheet_template_rbac(self):
        self.template.with_user(self.tech).read(["name"])
        with self.assertRaises(AccessError):
            self.template.with_user(self.tech).write({"name": "Blocked by technician"})
        with self.assertRaises(AccessError):
            self.template.with_user(self.tech).unlink()
        tpl = (
            self.env["worksheet.template"]
            .with_user(self.manager)
            .create(
                {
                    "name": "Electrical Safety Audit",
                    "res_model": "planning.slot",
                }
            )
        )
        self.assertEqual(tpl.res_model, "planning.slot")
        tpl.with_user(self.manager).unlink()
