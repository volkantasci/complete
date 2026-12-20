# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEquityInstall(TransactionCase):
    def test_icon_starts_with_svg_root(self):
        icon_path = Path(get_module_path("equity")) / "static" / "description" / "icon.svg"
        self.assertTrue(icon_path.read_text(encoding="utf-8").startswith("<svg"))
        portal_icon = (
            Path(get_module_path("equity")) / "static" / "src" / "img" / "portal-equity.svg"
        )
        self.assertTrue(portal_icon.read_text(encoding="utf-8").startswith("<svg"))

    def test_manifest_models_and_views(self):
        module = self.env["ir.module.module"].search([("name", "=", "equity")], limit=1)
        self.assertTrue(module, "The equity module record must exist")
        self.assertEqual(module.state, "installed")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)
        self.assertIn("portal", module.dependencies_id.mapped("name"))

        for model_name in (
            "equity.security.class",
            "equity.transaction",
            "equity.valuation",
            "equity.ubo",
            "equity.cap.table",
            "equity.mail.compose.message",
        ):
            self.assertIn(model_name, self.env, f"Missing model {model_name}")

        for xmlid in (
            "equity.res_groups_privilege_equity",
            "equity.group_equity_viewer",
            "equity.group_equity_manager",
            "equity.equity_ubo_form_mail_activity",
            "equity.equity_shareholder_email_template",
            "equity.equity_ubo_form_email_template",
            "equity.mail_notification_light",
            "equity.equity_portal_entry",
            "equity.equity_ubo_report",
            "equity.action_equity_ubo_report",
            "equity.action_equity_cap_table",
            "equity.action_equity_valuation_graph",
            "equity.action_equity_dashboard_res_partner",
            "equity.action_equity_request_ubo_form",
            "equity.action_equity_transaction",
            "equity.action_equity_valuation",
            "equity.action_equity_ubo",
            "equity.action_equity_security_class",
            "equity.action_equity_cap_table_pivot",
            "equity.menu_equity",
            "equity.menu_equity_dashboard",
            "equity.menu_equity_ownership",
            "equity.menu_equity_transactions",
            "equity.menu_equity_valuations",
            "equity.menu_equity_ubos",
            "equity.menu_equity_reporting",
            "equity.menu_equity_cap_table",
            "equity.menu_equity_cap_table_pivot",
            "equity.menu_equity_valuation",
            "equity.menu_equity_configuration",
            "equity.menu_equity_security_classes",
            "equity.view_equity_transaction_kanban",
            "equity.view_partner_equity_kanban",
            "equity.view_partner_form_equity",
            "equity.view_equity_cap_table_pivot",
        ):
            self.assertTrue(
                self.env.ref(xmlid, raise_if_not_found=False),
                f"Missing XML ID {xmlid}",
            )

        viewer = self.env.ref("equity.group_equity_viewer")
        manager = self.env.ref("equity.group_equity_manager")
        self.assertIn(self.env.ref("base.group_user"), viewer.implied_ids)
        self.assertIn(viewer, manager.implied_ids)
        self.assertIn(self.env.ref("base.user_admin"), manager.user_ids)

        portal_entry = self.env.ref("equity.equity_portal_entry")
        self.assertEqual(portal_entry.url, "/my/equity")
        self.assertEqual(portal_entry.placeholder_count, "transaction_count")

        report = self.env.ref("equity.action_equity_ubo_report")
        self.assertEqual(report.report_name, "equity.equity_ubo_report")
        self.assertEqual(report.report_type, "qweb-pdf")

        self.assertEqual(
            self.env["ir.model.data"].search_count(
                [("module", "=", "equity"), ("model", "=", "ir.access")]
            ),
            19,
            "All canonical equity access records must be present",
        )
