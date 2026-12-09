# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityControlWorksheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Quality Branch B"})
        cls.ws_type = cls.env.ref("quality_control_worksheet.test_type_worksheet")
        cls.team_a = cls.env["quality.alert.team"]._get_quality_team(cls.company_a.id)
        cls.team_b = cls.env["quality.alert.team"].create(
            {"name": "Branch B QA", "company_id": cls.company_b.id}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Precision Bearing", "type": "consu"}
        )
        cls.picking_type_in = cls.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", cls.company_a.id)],
            limit=1,
        )
        cls.picking_type_b = cls.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", cls.company_b.id)],
            limit=1,
        )
        cls.template = cls.env["worksheet.template"].create(
            {
                "name": "Receiving Seal Check",
                "res_model": "quality.check",
                "worksheet_properties_definition": [
                    {"name": "seal_ok", "type": "boolean", "string": "Safety Seal Verified"},
                    {"name": "notes", "type": "char", "string": "Inspector Remark"},
                ],
            }
        )

    def test_a16_company_restriction_blocked_by_point_in_other_company(self):
        point = self.env["quality.point"].create(
            {
                "title": "Branch B Worksheet Gate",
                "company_id": self.company_b.id,
                "team_id": self.team_b.id,
                "picking_type_ids": [Command.set(self.picking_type_b.ids)],
                "test_type_id": self.ws_type.id,
                "worksheet_template_id": self.template.id,
            }
        )
        self.assertGreaterEqual(self.template.worksheet_count, 1)
        with self.assertRaises(UserError):
            self.template.write({"company_id": self.company_a.id})
        point.unlink()

    def test_a17_template_inheritance_validation_wizard_and_report(self):
        point = self.env["quality.point"].create(
            {
                "title": "Seal Verification",
                "company_id": self.company_a.id,
                "team_id": self.team_a.id,
                "picking_type_ids": [Command.set(self.picking_type_in.ids)],
                "product_ids": [Command.set(self.product.ids)],
                "test_type_id": self.ws_type.id,
                "worksheet_template_id": self.template.id,
                "worksheet_success_conditions": "[('worksheet_properties.seal_ok', '=', True)]",
            }
        )
        check_fail = self.env["quality.check"].create(
            {
                "point_id": point.id,
                "product_id": self.product.id,
                "company_id": self.company_a.id,
                "worksheet_properties": {"seal_ok": False, "notes": "Broken shrink wrap"},
            }
        )
        self.assertEqual(check_fail.worksheet_template_id, self.template)
        self.assertTrue(check_fail._is_pass_fail_applicable())
        check_fail.action_worksheet_check()
        self.assertEqual(check_fail.quality_state, "fail")

        check_pass = self.env["quality.check"].create(
            {
                "point_id": point.id,
                "product_id": self.product.id,
                "company_id": self.company_a.id,
                "worksheet_properties": {"seal_ok": True, "notes": "Intact lot"},
            }
        )
        check_pass.action_worksheet_check()
        self.assertEqual(check_pass.quality_state, "pass")

        # Empty template check blocked on validate
        empty_chk = self.env["quality.check"].create(
            {
                "title": "No Template Check",
                "team_id": self.team_a.id,
                "test_type_id": self.ws_type.id,
                "company_id": self.company_a.id,
            }
        )
        with self.assertRaises(UserError):
            empty_chk.action_worksheet_check()

        # Multi-step wizard opens worksheet modal and steps next/prev
        c1 = self.env["quality.check"].create(
            {"point_id": point.id, "product_id": self.product.id, "company_id": self.company_a.id}
        )
        c2 = self.env["quality.check"].create(
            {"point_id": point.id, "product_id": self.product.id, "company_id": self.company_a.id}
        )
        act1 = (c1 | c2).action_open_quality_check_wizard()
        self.assertEqual(act1["res_model"], "quality.check")
        self.assertEqual(act1["res_id"], c1.id)
        act2 = c1.with_context(act1["context"]).action_generate_next_window()
        self.assertEqual(act2["res_id"], c2.id)
        act_back = c2.with_context(act2["context"]).action_generate_previous_window()
        self.assertEqual(act_back["res_id"], c1.id)

        # Printout embeds shared worksheet section
        self.env.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "quality_control.report_quality_check", check_pass.ids
        )
        rendered = html.decode()
        self.assertIn("Worksheet", rendered)
        self.assertIn("Intact lot", rendered)

    def test_a19_quality_user_and_manager_acls(self):
        group_user = self.env.ref("quality.group_quality_user")
        group_mgr = self.env.ref("quality.group_quality_manager")
        q_user = self.env["res.users"].create(
            {
                "name": "QA Inspector",
                "login": "qa_ws_inspector_test",
                "group_ids": [Command.set([self.env.ref("base.group_user").id, group_user.id])],
            }
        )
        q_mgr = self.env["res.users"].create(
            {
                "name": "QA Lead",
                "login": "qa_ws_lead_test",
                "group_ids": [Command.set([self.env.ref("base.group_user").id, group_mgr.id])],
            }
        )
        self.assertEqual(self.template.with_user(q_user).name, "Receiving Seal Check")
        with self.assertRaises(AccessError):
            self.template.with_user(q_user).write({"name": "Unauthorized Rename"})

        created = (
            self.env["worksheet.template"]
            .with_user(q_mgr)
            .create({"name": "Manager Created QA Sheet", "res_model": "quality.check"})
        )
        created.with_user(q_mgr).write({"name": "Manager Updated QA Sheet"})
        created.with_user(q_mgr).unlink()
