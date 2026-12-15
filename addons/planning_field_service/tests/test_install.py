# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPlanningFieldServiceInstall(TransactionCase):
    def test_module_metadata_and_models(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "planning_field_service")], limit=1
        )
        self.assertTrue(module)
        self.assertEqual(module.state, "installed")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        for model in (
            "planning.slot",
            "planning.analysis.report",
            "report.planning_field_service.worksheet_custom",
        ):
            self.assertIn(model, self.env)

    def test_views_and_actions_load(self):
        for xmlid in (
            "planning_field_service.field_service_slot_form_view",
            "planning_field_service.field_service_slot_list_view",
            "planning_field_service.field_service_slot_kanban_view",
            "planning_field_service.field_service_slot_search_view",
            "planning_field_service.field_service_analysis_search_view",
            "planning_field_service.field_service_res_config_settings_view",
            "planning_field_service.action_planning_field_service_map_by_resource",
            "planning_field_service.action_planning_field_service_live_map",
            "planning_field_service.action_planning_field_service_map_timeline",
            "planning_field_service.intervention_report",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), f"Missing {xmlid}")
        for model in ("planning.slot", "planning.analysis.report", "res.config.settings"):
            view = self.env["ir.ui.view"].search_read(
                [
                    ("model", "=", model),
                    ("type", "in", ("form", "list", "kanban", "search", "map")),
                ],
                fields=["id", "type"],
            )
            self.assertTrue(view)
        self.env["planning.slot"].search_read(
            [], fields=["partner_id", "priority", "state"], limit=1
        )
        self.env["planning.analysis.report"].search_read(
            [], fields=["partner_id", "priority", "partner_city"], limit=1
        )

    def test_default_email_templates_and_company_defaults(self):
        template = self.env.ref(
            "planning_field_service.mail_template_data_intervention_details",
            raise_if_not_found=False,
        )
        self.assertTrue(template)
        company = self.env.company
        self.assertTrue(company.field_service_confirmation_email)
        self.assertEqual(company.field_service_confirmation_mail_template_id, template)
