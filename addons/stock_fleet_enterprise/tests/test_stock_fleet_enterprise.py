# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.stock_fleet_enterprise import uninstall_hook
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestStockFleetEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.out_type = cls.warehouse.out_type_id
        cls.dock_a = cls.env["stock.location"].create(
            {
                "name": "Dock A",
                "usage": "internal",
                "location_id": cls.warehouse.view_location_id.id,
                "barcode": "DOCK-A",
            }
        )
        cls.dock_b = cls.env["stock.location"].create(
            {
                "name": "Dock B",
                "usage": "internal",
                "location_id": cls.warehouse.view_location_id.id,
                "barcode": "DOCK-B",
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Fleet Customer"})
        cls.product = cls.env["product.product"].create(
            {"name": "Fleet Cargo", "is_storable": True}
        )
        cls.operator = cls.env["res.users"].create(
            {
                "name": "Dock Operator",
                "login": "fleet_dock_operator",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id])],
            }
        )
        now = fields.Datetime.now().replace(hour=8, minute=0, second=0, microsecond=0)
        cls.now = now
        cls.picking = cls.env["stock.picking"].create(
            {
                "partner_id": cls.partner.id,
                "picking_type_id": cls.out_type.id,
                "location_id": cls.out_type.default_location_src_id.id,
                "location_dest_id": cls.out_type.default_location_dest_id.id,
                "scheduled_date": now,
            }
        )
        cls.picking2 = cls.env["stock.picking"].create(
            {
                "partner_id": cls.partner.id,
                "picking_type_id": cls.out_type.id,
                "location_id": cls.out_type.default_location_src_id.id,
                "location_dest_id": cls.out_type.default_location_dest_id.id,
                "scheduled_date": now,
            }
        )
        cls.batch = cls.env["stock.picking.batch"].create(
            {
                "picking_type_id": cls.out_type.id,
                "picking_ids": [Command.set([cls.picking.id, cls.picking2.id])],
                "scheduled_date": now,
                "end_date": now + timedelta(hours=2),
                "dock_id": cls.dock_a.id,
                "user_id": cls.operator.id,
            }
        )

    def test_dispatch_gantt_view_configuration_and_action(self):
        arch = self.env["stock.picking.batch"].get_view(
            view_id=self.env.ref("stock_fleet_enterprise.view_stock_picking_batch_gantt").id,
            view_type="gantt",
        )["arch"]
        for expected in (
            'date_start="scheduled_date"',
            'date_stop="end_date"',
            'default_group_by="dock_id,user_id"',
            'default_scale="week"',
            'js_class="stock_picking_batch_gantt"',
            'pill_label="True"',
            'total_row="1"',
            'color="vehicle_id"',
            'create="0"',
            'delete="0"',
            'card_id="stock.stock_picking_batch_card"',
        ):
            self.assertIn(expected, arch)
        self.assertIn('name="dock_id"', arch)
        self.assertIn('name="user_id"', arch)
        self.assertIn('name="vehicle_id"', arch)

        action = self.env.ref("stock.stock_picking_batch_action")
        modes = action.view_mode.split(",")
        for mode in ("list", "kanban", "form", "gantt", "graph", "pivot", "calendar"):
            self.assertIn(mode, modes)

    def test_gantt_data_retains_recent_empty_dock_and_user_rows(self):
        # A batch inside the trailing 30-day lookback whose own dates fall before the
        # displayed window still contributes its dock row to the grouped timeline.
        past = self.now - timedelta(days=10)
        future_batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.out_type.id,
                "picking_ids": [Command.set([self.picking.id])],
                "scheduled_date": past,
                "end_date": past + timedelta(hours=2),
                "dock_id": self.dock_b.id,
                "user_id": self.operator.id,
            }
        )
        data = self.env["stock.picking.batch"].get_gantt_data(
            domain=[("id", "=", -1)],
            groupby=["dock_id"],
            read_specification={"name": {}},
            start_date=self.now - timedelta(days=1),
            stop_date=self.now + timedelta(days=7),
        )
        group_ids = [
            group["dock_id"][0]
            for group in data["groups"]
            if isinstance(group.get("dock_id"), (list, tuple)) and group["dock_id"]
        ]
        self.assertIn(self.dock_a.id, group_ids)
        self.assertIn(self.dock_b.id, group_ids)
        added = [
            g for g in data["groups"]
            if g.get("dock_id") and g["dock_id"][0] == self.dock_b.id
        ]
        self.assertTrue(any(g["__record_ids"] == [] for g in added))

        # A single dock in the window is returned with its request records, no duplicates.
        dock_data = self.env["stock.picking.batch"].get_gantt_data(
            domain=[("id", "=", self.batch.id)],
            groupby=["dock_id"],
            read_specification={"name": {}},
            start_date=self.now - timedelta(days=1),
            stop_date=self.now + timedelta(days=7),
        )
        dock_matches = [
            g for g in dock_data["groups"]
            if g.get("dock_id") and g["dock_id"][0] == self.dock_a.id
        ]
        self.assertEqual(len(dock_matches), 1)
        self.assertIn(self.batch.id, dock_matches[0]["__record_ids"])

        # Groupings other than a single dock/user are passed through unchanged.
        plain = self.env["stock.picking.batch"].get_gantt_data(
            domain=[("id", "=", -1)],
            groupby=["dock_id", "user_id"],
            read_specification={"name": {}},
            start_date=self.now - timedelta(days=1),
            stop_date=self.now + timedelta(days=7),
        )
        self.assertNotIn(self.dock_b.id, [
            g.get("dock_id")[0] for g in plain["groups"] if g.get("dock_id")
        ])
        self.assertTrue(future_batch.exists())

    def test_map_action_scope_context_and_optimized_routing(self):
        action = self.batch.action_picking_map_view()
        self.assertEqual(action["res_model"], "stock.picking")
        self.assertEqual(action["domain"], [("id", "in", self.batch.picking_ids.ids)])
        self.assertEqual(
            action["context"],
            {
                "active_model": "stock.picking.batch",
                "active_id": self.batch.id,
                "hide_routing_notice": True,
            },
        )
        map_view = self.env.ref("stock_fleet_enterprise.stock_picking_view_map")
        self.assertIn('routing="optimized"', map_view.arch)
        self.assertIn('panel_title="Batch Transfers"', map_view.arch)
        self.assertIn('default_order="batch_sequence"', map_view.arch)
        self.assertIn('res_partner="partner_id"', map_view.arch)

        # The map view is loadable through the batch map action.
        arch = self.env["stock.picking"].get_view(view_id=map_view.id, view_type="map")["arch"]
        self.assertIn('routing="optimized"', arch)
        self.assertIn('name="batch_sequence"', arch)

    def test_plan_batch_dialog_action_and_form_view(self):
        action = self.batch.action_open_batch_from_gantt_view()
        plan_view = self.env.ref("stock_fleet_enterprise.stock_picking_batch_view_form_plan_batch")
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "stock.picking.batch")
        self.assertEqual(action["res_id"], self.batch.id)
        self.assertEqual(action["view_mode"], "form")
        self.assertEqual(action["views"], [(plan_view.id, "form")])
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["name"], "Plan Batch")
        arch = self.env["stock.picking.batch"].get_view(
            view_id=plan_view.id, view_type="form"
        )["arch"]
        for expected in (
            'name="action_picking_map_view"',
            'name="page_detailed_operations"',
            'name="scheduled_date"',
            "widget=\"daterange\"",
            'options="{\'end_date_field\': \'end_date\', \'always_range\': True}"',
            'name="vehicle_category_id"',
            'readonly="1"',
            'special="save"',
            'special="cancel"',
        ):
            self.assertIn(expected, arch)
        self.assertLess(
            arch.index('name="page_detailed_operations"'),
            arch.index('name="page_operations"'),
        )
        self.assertNotIn('name="button_box"', arch)

    def test_map_button_on_form_and_card_and_uninstall_hook(self):
        form_arch = self.env["stock.picking.batch"].get_view(
            view_id=self.env.ref("stock_fleet_enterprise.stock_picking_batch_form").id,
            view_type="form",
        )["arch"]
        self.assertIn('name="action_picking_map_view"', form_arch)
        self.assertIn('invisible="state != \'in_progress\'"', form_arch)
        card_arch = self.env["stock.picking.batch"].get_view(
            view_id=self.env.ref("stock_fleet_enterprise.stock_picking_batch_card").id,
            view_type="kanban",
        )["arch"]
        self.assertIn('name="action_picking_map_view"', card_arch)
        self.assertIn("record.state.raw_value === 'in_progress'", card_arch)

        from odoo.addons.stock_fleet_enterprise import uninstall_hook as hook

        hook(self.env)
        batch_action = self.env.ref("stock.stock_picking_batch_action")
        self.assertEqual(batch_action.view_mode, "list,kanban,form")
        self.assertIs(uninstall_hook, hook)
