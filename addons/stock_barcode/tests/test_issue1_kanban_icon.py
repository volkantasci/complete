# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Issue #1: standard kanban views win by default and Barcode app shows an icon."""

import base64

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open


@tagged("post_install", "-at_install")
class TestStockBarcodeIssue1ViewsIcon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.views = cls.env["ir.ui.view"]
        cls.ptype = cls.env.ref("stock.stock_picking_type_kanban")
        cls.barcode_ptype = cls.env.ref("stock_barcode.view_picking_type_barcode_kanban")
        cls.picking = cls.env.ref("stock.stock_picking_kanban")
        cls.barcode_picking = cls.env.ref("stock_barcode.view_picking_barcode_kanban")

    def test_01_barcode_kanban_views_lose_default_tie_break(self):
        """Standard picking type and picking kanbans are the lowest priority primary views."""
        for model in ("stock.picking.type", "stock.picking"):
            candidates = self.views.search(
                [("model", "=", model), ("type", "=", "kanban"), ("mode", "=", "primary")],
                order="priority,name,id",
            )
            self.assertEqual(
                candidates[:2].mapped("name"),
                [f"{model}.kanban", f"{model}.barcode.kanban"],
                f"standard kanban first for {model}: {candidates[:2].mapped('name')}",
            )
        self.assertGreater(self.barcode_ptype.priority, self.ptype.priority)
        self.assertGreater(self.barcode_picking.priority, self.picking.priority)

    def test_02_inventory_overview_defaults_to_standard_kanban(self):
        standard_id = self.views.default_view("stock.picking.type", "kanban")
        self.assertEqual(standard_id, self.ptype.id)
        self.assertNotEqual(standard_id, self.barcode_ptype.id)
        action = self.env.ref("stock.stock_picking_type_action")
        self.assertEqual(action.view_mode, "kanban,form")
        self.assertFalse(action.view_id)
        kanban_view = self.env["stock.picking.type"].get_view(view_type="kanban")
        self.assertEqual(kanban_view["id"], self.ptype.id)
        self.assertIn("stock_dashboard_kanban", kanban_view["arch"])
        # Clicking a standard Overview card opens the standard transfer action.
        ptype = self.env["stock.picking.type"].search([("code", "=", "outgoing")], limit=1)
        if ptype:
            card_action = ptype.get_stock_picking_action_picking_type()
            card_kanban = {mode: vid for vid, mode in card_action["views"]}.get("kanban")
            self.assertIs(card_kanban, False)
            self.assertEqual(self.views.default_view("stock.picking", "kanban"), self.picking.id)

    def test_03_explicit_barcode_picking_type_action_keeps_barcode_kanban(self):
        action = self.env.ref("stock_barcode.stock_picking_type_action_kanban")
        self.assertEqual(action.view_id, self.barcode_ptype)
        self.assertEqual({mode: vid for vid, mode in action.views}["kanban"], self.barcode_ptype.id)
        loaded = self.env["stock.picking.type"].get_view(self.barcode_ptype.id, "kanban")
        self.assertEqual(loaded["id"], self.barcode_ptype.id)
        self.assertIn("stock_barcode_picking_type_kanban", loaded["arch"])
        # The barcode menu/operation-type helper still targets the barcode action.
        ptype = self.env["stock.picking.type"].search([("code", "=", "incoming")], limit=1)
        self.assertTrue(ptype)
        opened = ptype.action_open_barcode_picking_list()
        barcode_picking_action = self.env.ref("stock_barcode.stock_picking_action_kanban")
        self.assertEqual(opened["id"], barcode_picking_action.id)
        self.assertEqual(opened["view_id"][0], self.barcode_picking.id)

    def test_04_transfers_without_explicit_view_use_standard_picking_kanban(self):
        standard_id = self.views.default_view("stock.picking", "kanban")
        self.assertEqual(standard_id, self.picking.id)
        self.assertNotEqual(standard_id, self.barcode_picking.id)
        action = self.env.ref("stock.action_picking_tree_all")
        self.assertFalse(action.view_id)
        self.assertIn("kanban", action.view_mode.split(","))
        kanban_views = [v for v, m in action.views if m == "kanban"]
        self.assertEqual(kanban_views, [False])
        loaded = self.env["stock.picking"].get_view(view_type="kanban")
        self.assertEqual(loaded["id"], self.picking.id)
        self.assertIn("o_kanban_mobile", loaded["arch"])
        self.assertNotIn("o_cb_picking_kanban", loaded["arch"])

    def test_05_explicit_barcode_picking_action_keeps_barcode_kanban(self):
        action = self.env.ref("stock_barcode.stock_picking_action_kanban")
        self.assertEqual(action.view_id, self.barcode_picking)
        self.assertEqual(
            {mode: vid for vid, mode in action.views}["kanban"], self.barcode_picking.id
        )
        loaded = self.env["stock.picking"].get_view(self.barcode_picking.id, "kanban")
        self.assertEqual(loaded["id"], self.barcode_picking.id)
        self.assertIn("stock_barcode_picking_kanban", loaded["arch"])

    def test_06_barcode_root_menu_has_icon_and_resolved_icon_data(self):
        menu = self.env.ref("stock_barcode.stock_barcode_menu")
        self.assertEqual(menu.web_icon, "base,static/img/icons/stock_barcode.png")
        self.assertFalse(menu.parent_id)
        icon_data = menu.web_icon_data
        self.assertTrue(icon_data)
        raw = icon_data.content
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        # Same bytes as the static base asset shipped with the image.
        with file_open("base/static/img/icons/stock_barcode.png", "rb") as asset:
            self.assertEqual(raw, asset.read())
        # The web client menu payload carries a usable icon data URI.
        web_menus = self.env["ir.ui.menu"].load_web_menus(False)
        app = next(
            m for m in web_menus.values() if m.get("xmlid") == "stock_barcode.stock_barcode_menu"
        )
        self.assertEqual(app["webIcon"], menu.web_icon)
        self.assertTrue(app["webIconData"].startswith("data:image/png;base64,"))
        encoded = app["webIconData"].split(",", 1)[1]
        self.assertEqual(base64.b64decode(encoded), raw)
