# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskInstall(TransactionCase):
    def test_core_data_and_models_loaded(self):
        team = self.env.ref("helpdesk.helpdesk_team1", raise_if_not_found=False)
        self.assertTrue(team, "Default Customer Care team must exist")
        self.assertEqual(team.name, "Customer Care")

        for xmlid in (
            "helpdesk.stage_new",
            "helpdesk.stage_in_progress",
            "helpdesk.stage_on_hold",
            "helpdesk.stage_solved",
            "helpdesk.stage_cancelled",
            "helpdesk.seq_helpdesk_ticket",
            "helpdesk.ir_cron_auto_close_ticket",
            "helpdesk.portal_helpdesk_ticket_entry",
        ):
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            self.assertTrue(rec, f"Expected XML ID {xmlid} to exist")

        for model_name in (
            "helpdesk.team",
            "helpdesk.ticket",
            "helpdesk.stage",
            "helpdesk.sla",
            "helpdesk.sla.status",
            "helpdesk.tag",
            "helpdesk.tag.assignment",
            "helpdesk.stage.delete.wizard",
            "helpdesk.ticket.report.analysis",
            "helpdesk.sla.report.analysis",
        ):
            self.assertIn(model_name, self.env)

    def test_new_company_provisions_default_team(self):
        new_company = self.env["res.company"].create({"name": "Nordic Support Corp"})
        team = self.env["helpdesk.team"].search([("company_id", "=", new_company.id)], limit=1)
        self.assertTrue(team)
        self.assertEqual(team.name, "Customer Care")
        self.assertTrue(team.stage_ids)

    def test_dashboard_and_personal_targets(self):
        dashboard = self.env["helpdesk.team"].retrieve_dashboard()
        for key in (
            "my_all",
            "my_high",
            "my_urgent",
            "today",
            "7days",
            "helpdesk_target_closed",
            "helpdesk_target_rating",
            "helpdesk_target_success",
            "helpdesk_sla_enable",
            "show_demo",
        ):
            self.assertIn(key, dashboard)

        self.env.user.write(
            {
                "helpdesk_target_closed": 9,
                "helpdesk_target_rating": 4.8,
                "helpdesk_target_success": 92.5,
            }
        )
        updated = self.env["helpdesk.team"].retrieve_dashboard()
        self.assertEqual(updated["helpdesk_target_closed"], 9)
        self.assertAlmostEqual(updated["helpdesk_target_rating"], 4.8, places=1)
        self.assertAlmostEqual(updated["helpdesk_target_success"], 92.5, places=1)

    def test_round2_regressions(self):
        # F2: check_features_enabled is callable as @api.model
        features = self.env["helpdesk.team"].check_features_enabled()
        self.assertIn("use_sla", features)
        self.assertIn("auto_assignment", features)

        # F3: Stage delete wizard action includes explicit 'views' list for Odoo 20 client
        stage = self.env.ref("helpdesk.stage_on_hold")
        wiz_action = stage.action_unlink_wizard()
        self.assertEqual(wiz_action["res_model"], "helpdesk.stage.delete.wizard")
        self.assertTrue(wiz_action.get("views"))
        self.assertEqual(wiz_action["views"][0][1], "form")

        # F4: Default Customer Care team has reminder email template attached
        team = self.env.ref("helpdesk.helpdesk_team1")
        expected_tpl = self.env.ref("helpdesk.auto_close_reminder_email_template")
        self.assertEqual(team.reminder_email_template_id, expected_tpl)

        # F5: Team ticket action scopes by team_id domain without removable search pill
        team_action_rec = self.env.ref("helpdesk.helpdesk_ticket_action_team")
        self.assertIn("team_id", team_action_rec.domain or "")
        act = team.action_view_ticket()
        self.assertEqual(act["domain"], [("team_id", "=", team.id)])
        self.assertNotIn("search_default_team_id", act.get("context", {}))
        self.assertEqual(act["context"].get("default_team_id"), team.id)
