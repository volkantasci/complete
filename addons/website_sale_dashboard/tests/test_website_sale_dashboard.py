# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteSaleDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.action = cls.env.ref("website_sale_dashboard.sale_dashboard")
        cls.salesman_group = cls.env.ref("sales_team.group_sale_salesman")
        cls.salesman = cls.env["res.users"].create({
            "name": "Dashboard Salesperson",
            "login": "dashboard_salesperson_d10",
            "email": "dashboard.salesperson@example.com",
            "group_ids": [
                Command.set([
                    cls.env.ref("base.group_user").id,
                    cls.salesman_group.id,
                ])
            ],
        })

    def test_dashboard_action_configuration(self):
        self.assertEqual(self.action.name, "eCommerce Dashboard")
        self.assertEqual(self.action.res_model, "sale.report")
        self.assertEqual(self.action.path, "ecommerce-dashboard")
        self.assertEqual(self.action.view_mode, "graph,pivot")
        self.assertIn("team_id.website_ids", self.action.domain)
        self.assertIn("search_default_confirmed", self.action.context)
        self.assertIn("search_default_filter_date", self.action.context)
        self.assertEqual(
            self.action.search_view_id,
            self.env.ref("website_sale.sale_report_view_search_website"),
        )
        view_modes = [view.view_mode for view in self.action.view_ids]
        self.assertEqual(view_modes, ["graph", "pivot"])
        self.assertEqual(
            self.action.view_ids[0].view_id,
            self.env.ref("website_sale_dashboard.view_online_sales_graph"),
        )
        self.assertEqual(
            self.action.view_ids[1].view_id,
            self.env.ref("website_sale_dashboard.view_online_sales_pivot"),
        )

    def test_dashboard_graph_and_pivot_views(self):
        graph = self.env.ref("website_sale_dashboard.view_online_sales_graph")
        pivot = self.env.ref("website_sale_dashboard.view_online_sales_pivot")
        self.assertEqual(graph.model, "sale.report")
        self.assertEqual(pivot.model, "sale.report")
        graph_arch = graph.arch_db
        self.assertIn('interval="day"', graph_arch)
        self.assertIn('name="price_subtotal"', graph_arch)
        self.assertIn('sample="1"', graph_arch)
        pivot_arch = pivot.arch_db
        self.assertIn('name="categ_id"', pivot_arch)
        self.assertIn('name="order_reference"', pivot_arch)
        self.assertIn('name="price_subtotal"', pivot_arch)
        self.assertIn('name="price_total"', pivot_arch)
        self.assertIn('display_quantity="1"', pivot_arch)
        self.assertIn('sample="1"', pivot_arch)

    def test_search_filters_unpaid_and_abandoned(self):
        search_view = self.env.ref("website_sale.sale_report_view_search_website")
        combined = search_view._get_combined_arch()
        self.assertTrue(combined.xpath("//field[@name='order_reference']"))
        unpaid = combined.xpath("//filter[@name='unpaid_orders']")
        abandoned = combined.xpath("//filter[@name='abandoned_carts']")
        self.assertEqual(len(unpaid), 1)
        self.assertEqual(len(abandoned), 1)
        self.assertIn("('state', '=', 'sent')", unpaid[0].get("domain"))
        self.assertIn("('is_abandoned_cart', '=', True)", abandoned[0].get("domain"))
        self.assertEqual(unpaid[0].get("string"), "Unpaid Orders")
        self.assertEqual(abandoned[0].get("string"), "Abandoned Carts")
        self.env["sale.report"].search_count([("state", "=", "sent")])
        self.env["sale.report"].search_count([("is_abandoned_cart", "=", True)])

    def test_dashboard_redirect_for_salesperson(self):
        result = self.env["website"].with_user(self.salesman).action_dashboard_redirect()
        self.assertEqual(result["id"], self.action.id)
        self.assertEqual(result["res_model"], "sale.report")
        self.assertEqual(result["path"], "ecommerce-dashboard")

    def test_digest_kpi_routes_to_dashboard(self):
        menu_id = self.env.ref("website.menu_website_configuration").id
        settings = self.env["digest.digest"]._get_kpi_custom_settings(
            self.env.company, self.env.user
        )
        self.assertEqual(
            settings["kpi_action"]["kpi_website_sale_total"],
            f"website_sale_dashboard.sale_dashboard?menu_id={menu_id}",
        )

    def test_dashboard_menu_activated_for_salesperson(self):
        menu = self.env.ref("website.menu_website_dashboard")
        self.assertTrue(menu.active)
        self.assertIn(self.salesman_group, menu.group_ids)
