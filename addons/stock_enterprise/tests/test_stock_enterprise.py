# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestStockEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Warehouse Analysis Company B"})
        cls.warehouse_a = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company_a.id)], limit=1
        )
        if not cls.warehouse_a:
            cls.warehouse_a = cls.env["stock.warehouse"].create(
                {"name": "Analysis Warehouse A", "code": "AWA", "company_id": cls.company_a.id}
            )
        cls.warehouse_b = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company_b.id)], limit=1
        )
        if not cls.warehouse_b:
            cls.warehouse_b = cls.env["stock.warehouse"].create(
                {"name": "Analysis Warehouse B", "code": "AWB", "company_id": cls.company_b.id}
            )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Analysis Customer", "partner_latitude": 41.01, "partner_longitude": 28.97}
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "Analysis Vendor", "partner_latitude": 39.92, "partner_longitude": 32.85}
        )
        cls.category = cls.env["product.category"].create({"name": "Analysis Goods"})
        cls.second_category = cls.env["product.category"].create({"name": "Analysis Supplies"})
        cls.storable = cls.env["product.product"].create(
            {
                "name": "Tracked Analysis Item",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.category.id,
            }
        )
        cls.storable_b = cls.env["product.product"].create(
            {
                "name": "Tracked Supply Item",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.second_category.id,
            }
        )
        cls.non_storable = cls.env["product.product"].create(
            {"name": "Service Analysis Item", "type": "service"}
        )
        cls.Report = cls.env["stock.report"]

    def _create_picking(
        self,
        picking_type,
        source,
        destination,
        product,
        qty,
        partner=None,
        origin=None,
        validate=True,
        done_qty=None,
    ):
        vals = {
            "picking_type_id": picking_type.id,
            "location_id": source.id,
            "location_dest_id": destination.id,
            "company_id": picking_type.company_id.id,
            "move_ids": [
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": qty,
                        "location_id": source.id,
                        "location_dest_id": destination.id,
                        "company_id": picking_type.company_id.id,
                    }
                )
            ],
        }
        if partner:
            vals["partner_id"] = partner.id
        if origin:
            vals["origin"] = origin
        picking = self.env["stock.picking"].create(vals)
        picking.action_confirm()
        if validate:
            done = qty if done_qty is None else done_qty
            picking.move_ids.quantity = done
            action = picking.button_validate()
            if (
                isinstance(action, dict)
                and action.get("res_model") == "stock.backorder.confirmation"
            ):
                wizard = self.env["stock.backorder.confirmation"].with_context(
                    **action.get("context", {})
                ).create({})
                wizard.process()
        return picking

    def _backdate(self, picking, scheduled_days_ago, created_days_ago, done_days_ago):
        self.env.flush_all()
        now = fields.Datetime.now()
        scheduled = now - timedelta(days=scheduled_days_ago)
        created = now - timedelta(days=created_days_ago)
        done = now - timedelta(days=done_days_ago)
        self.env.cr.execute(
            """
            UPDATE stock_picking
               SET scheduled_date = %s, create_date = %s, date_done = %s
             WHERE id = %s
            """,
            (scheduled, created, done, picking.id),
        )
        self.env.cr.execute(
            "UPDATE stock_move SET date = %s WHERE picking_id = %s",
            (done, picking.id),
        )
        self.env.invalidate_all()
        return scheduled, created, done

    def _done_moves(self, **domain):
        return self.Report.search([("picking_id.state", "=", "done"), *domain.items()])

    def test_install(self):
        module = self.env["ir.module.module"].search([("name", "=", "stock_enterprise")])
        self.assertEqual(module.state, "installed")

    def test_a1_dependency_graph_and_views_loaded(self):
        self.assertEqual(self.env.ref("stock.model_stock_picking").model, "stock.picking")
        for name in ("web_cohort", "web_map"):
            module = self.env["ir.module.module"].search([("name", "=", name)])
            self.assertEqual(module.state, "installed", name)
        self.assertEqual(self.Report._name, "stock.report")
        self.assertIn("graph", self.Report.get_views([(False, "graph")])["views"])
        self.assertIn("pivot", self.Report.get_views([(False, "pivot")])["views"])
        self.assertIn("cohort", self.Report.get_views([(False, "cohort")])["views"])
        self.assertIn("list", self.Report.get_views([(False, "list")])["views"])
        self.assertIn("form", self.Report.get_views([(False, "form")])["views"])
        menu = self.env.ref("stock_enterprise.stock_dashboard_menuitem")
        self.assertEqual(menu.parent_id, self.env.ref("stock.menu_warehouse_report"))
        self.assertEqual(menu.sequence, 300)
        self.assertIn(self.env.ref("base.group_no_one"), menu.group_ids)
        action = self.env.ref("stock_enterprise.stock_report_action_performance")
        self.assertEqual(action.name, "Warehouse Analysis")
        self.assertEqual(action.res_model, "stock.report")
        self.assertEqual(action.view_mode, "graph,pivot,cohort,list,form")
        self.assertIn("search_default_done_deliveries", action.context)
        self.assertIn("search_default_filter_date_done", action.context)
        self.assertIn("picking_type_code", action.domain)

    def test_a8_report_excludes_non_storable_and_computes_metrics(self):
        customer_loc = self.env.ref("stock.stock_location_customers")
        supplier_loc = self.env.ref("stock.stock_location_suppliers")
        stock_loc = self.warehouse_a.lot_stock_id
        self.env["stock.quant"]._update_available_quantity(self.storable, stock_loc, 10.0)
        delivery = self._create_picking(
            self.warehouse_a.out_type_id,
            stock_loc,
            customer_loc,
            self.storable,
            2.0,
            partner=self.customer,
            origin="SO-ANALYSIS-1",
        )
        self.assertEqual(delivery.state, "done")
        scheduled, created, done = self._backdate(delivery, 5.0, 7.0, 2.0)
        delay_days = (done - scheduled).total_seconds() / 86400.0
        cycle_days = (done - created).total_seconds() / 86400.0
        rows = self.Report.search([("picking_id", "=", delivery.id)])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertAlmostEqual(row.delay, round(delay_days, 2), places=2)
        self.assertAlmostEqual(row.cycle_time, round(cycle_days, 2), places=2)
        self.assertTrue(row.is_late)
        self.assertFalse(row.is_backorder)
        self.assertEqual(row.picking_type_code, "outgoing")
        self.assertEqual(row.operation_type_id, self.warehouse_a.out_type_id)
        self.assertEqual(row.partner_id, self.customer)
        self.assertEqual(row.product_id, self.storable)
        self.assertEqual(row.categ_id, self.category)
        self.assertEqual(row.company_id, self.company_a)
        self.assertEqual(row.picking_name, delivery.name)
        self.assertEqual(row.reference, delivery.name)
        self.assertEqual(row.state, "done")
        self.assertEqual(row.product_qty, 2.0)
        self.assertEqual(row.display_name, f"{delivery.name} - {self.storable.display_name}")
        # On-time deliveries are not late
        receipt = self._create_picking(
            self.warehouse_a.in_type_id,
            supplier_loc,
            stock_loc,
            self.storable,
            4.0,
            partner=self.vendor,
        )
        self._backdate(receipt, 1.0, 3.0, 2.0)
        receipt_row = self.Report.search([("picking_id", "=", receipt.id)])
        self.assertEqual(len(receipt_row), 1)
        self.assertFalse(receipt_row.is_late)
        self.assertLess(receipt_row.delay, 0.0)
        self.assertEqual(receipt_row.picking_type_code, "incoming")
        # Backorder flag comes from the transfer link
        backorder_picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse_a.out_type_id.id,
                "location_id": stock_loc.id,
                "location_dest_id": customer_loc.id,
                "backorder_id": delivery.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.storable.id,
                            "product_uom_qty": 1.0,
                            "location_id": stock_loc.id,
                            "location_dest_id": customer_loc.id,
                            "company_id": self.company_a.id,
                        }
                    )
                ],
            }
        )
        backorder_row = self.Report.search([("picking_id", "=", backorder_picking.id)])
        self.assertEqual(len(backorder_row), 1)
        self.assertTrue(backorder_row.is_backorder)
        self.assertFalse(backorder_row.is_late)
        self.assertFalse(backorder_row.date_done)
        # Internal transfers and a second category are reported too
        internal_loc = self.warehouse_a.lot_stock_id
        internal_dest = self.env["stock.location"].search(
            [("usage", "=", "internal"), ("company_id", "=", self.company_a.id),
             ("id", "!=", internal_loc.id)],
            limit=1,
        )
        if not internal_dest:
            internal_dest = self.env["stock.location"].create(
                {
                    "name": "Analysis Internal Shelf",
                    "usage": "internal",
                    "location_id": internal_loc.id,
                    "company_id": self.company_a.id,
                }
            )
        self.env["stock.quant"]._update_available_quantity(self.storable_b, internal_loc, 3.0)
        internal = self._create_picking(
            self.warehouse_a.int_type_id,
            internal_loc,
            internal_dest,
            self.storable_b,
            1.0,
            partner=self.customer,
        )
        internal_row = self.Report.search([("picking_id", "=", internal.id)])
        self.assertEqual(len(internal_row), 1)
        self.assertEqual(internal_row.picking_type_code, "internal")
        self.assertEqual(internal_row.categ_id, self.second_category)
        self.assertEqual(internal_row.operation_type_id, self.warehouse_a.int_type_id)
        # Non-storable products never appear in the report
        service_picking = self._create_picking(
            self.warehouse_a.out_type_id,
            stock_loc,
            customer_loc,
            self.non_storable,
            1.0,
            partner=self.customer,
        )
        self.assertFalse(self.Report.search([("picking_id", "=", service_picking.id)]))
        # Grouped averages work for the pivot and graph measures
        groups = self.Report._read_group(
            [("picking_id", "in", (delivery | receipt | backorder_picking).ids)],
            ["operation_type_id"],
            ["cycle_time:avg", "delay:avg"],
        )
        self.assertTrue(groups)

    def test_a8_partial_delivery_backorder_is_flagged(self):
        customer_loc = self.env.ref("stock.stock_location_customers")
        stock_loc = self.warehouse_a.lot_stock_id
        self.env["stock.quant"]._update_available_quantity(self.storable, stock_loc, 6.0)
        partial = self._create_picking(
            self.warehouse_a.out_type_id,
            stock_loc,
            customer_loc,
            self.storable,
            3.0,
            partner=self.customer,
            done_qty=1.0,
        )
        self.assertTrue(partial.backorder_ids)
        self.assertEqual(partial.state, "done")
        backorder = partial.backorder_ids
        rows = self.Report.search([("picking_id", "=", backorder.id)])
        self.assertTrue(rows)
        self.assertTrue(all(row.is_backorder for row in rows))

    def test_a8_view_architectures_and_transfer_actions(self):
        search_arch = self.Report.get_views([(False, "search")])["views"]["search"]["arch"]
        for name in ("done", "done_deliveries", "done_receipts", "filter_date_done"):
            self.assertIn(name, search_arch)
        self.assertIn('date="date_done"', search_arch)
        self.assertIn('default_period="month"', search_arch)
        graph_arch = self.Report.get_views([(False, "graph")])["views"]["graph"]["arch"]
        self.assertIn("date_done", graph_arch)
        self.assertIn("cycle_time", graph_arch)
        self.assertIn("delay", graph_arch)
        pivot_arch = self.Report.get_views([(False, "pivot")])["views"]["pivot"]["arch"]
        self.assertIn("operation_type_id", pivot_arch)
        self.assertIn("categ_id", pivot_arch)
        cohort_arch = self.Report.get_views([(False, "cohort")])["views"]["cohort"]["arch"]
        self.assertIn("creation_date", cohort_arch)
        self.assertIn("date_done", cohort_arch)
        self.assertIn('interval="day"', cohort_arch)
        self.assertIn('mode="churn"', cohort_arch)
        perf_action = self.env.ref("stock_enterprise.stock_report_action_performance")
        self.assertIn("cohort", perf_action.view_mode.split(","))
        for xmlid in (
            "stock.action_picking_tree_waiting",
            "stock.action_picking_tree_all",
            "stock.action_picking_tree_late",
            "stock.stock_picking_action_picking_type",
            "stock.action_picking_tree_ready",
        ):
            action = self.env.ref(xmlid)
            self.assertEqual(action.view_mode, "list,kanban,form,calendar,map", xmlid)
        map_view = self.env.ref("stock_enterprise.stock_map_view")
        self.assertEqual(map_view.type, "map")
        self.assertEqual(map_view.priority, 3)
        self.assertEqual(map_view.model, "stock.picking")
        arch = map_view.arch_db
        self.assertIn('res_partner="partner_id"', arch)
        self.assertIn('hide_address="1"', arch)
        self.assertIn('js_class="stock_map"', arch)
        self.assertIn('name="name"', arch)
        self.assertIn('name="scheduled_date"', arch)
        move_view = self.env.ref("stock_enterprise.stock_enterprise_move_tree_view")
        self.assertEqual(move_view.priority, 1000)
        self.assertIn('create="0"', move_view.arch_db)
        self.assertIn('delete="0"', move_view.arch_db)
        for fname in ("date", "reference", "product_id", "company_id", "product_uom_qty", "uom_id"):
            self.assertIn(fname, move_view.arch_db)

    def test_q2_settings_whatsapp_guard(self):
        company = self.env["res.company"].create({"name": "WhatsApp Setting Company"})
        company.write({"stock_text_confirmation": True, "stock_confirmation_type": "whatsapp"})
        self.assertEqual(company.stock_confirmation_type, "whatsapp")
        company_selection = self.env["res.company"].fields_get(
            ["stock_confirmation_type"]
        )["stock_confirmation_type"]["selection"]
        self.assertIn("whatsapp", dict(company_selection))
        settings_selection = self.env["res.config.settings"].fields_get(
            ["stock_confirmation_type"]
        )["stock_confirmation_type"]["selection"]
        self.assertIn("whatsapp", dict(settings_selection))
        whatsapp_module = (
            self.env["ir.module.module"].sudo().search([("name", "=", "whatsapp_stock")])
        )
        self.assertFalse(whatsapp_module, "whatsapp_stock must stay out of scope")
        settings = self.env["res.config.settings"].create(
            {
                "company_id": company.id,
                "stock_text_confirmation": True,
                "stock_confirmation_type": "whatsapp",
            }
        )
        settings._onchange_stock_confirmation_fields()
        self.assertFalse(settings.module_whatsapp_stock)
        settings.execute()
        self.assertEqual(company.stock_confirmation_type, "whatsapp")
        arch = self.env["res.config.settings"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn("se_whatsapp_confirmation_notice", arch)
        self.assertIn("module_whatsapp_stock", arch)

    def test_a10_rbac_and_multi_company_scope(self):
        manager = new_test_user(
            self.env,
            login="se_report_manager",
            groups="base.group_user,stock.group_stock_manager",
            company_id=self.company_a.id,
            company_ids=[Command.set([self.company_a.id, self.company_b.id])],
        )
        stock_user = new_test_user(
            self.env,
            login="se_report_user",
            groups="base.group_user,stock.group_stock_user",
            company_id=self.company_a.id,
            company_ids=[Command.set([self.company_a.id])],
        )
        with self.assertRaises(AccessError):
            self.Report.with_user(stock_user).search([])
        # Create one picking in each company
        customer_loc = self.env.ref("stock.stock_location_customers")
        product_b = self.env["product.product"].with_company(self.company_b).create(
            {
                "name": "Tracked Company B Item",
                "type": "consu",
                "is_storable": True,
                "categ_id": self.category.id,
                "company_id": self.company_b.id,
            }
        )
        picking_a = self._create_picking(
            self.warehouse_a.out_type_id,
            self.warehouse_a.lot_stock_id,
            customer_loc,
            self.storable,
            1.0,
            partner=self.customer,
        )
        qty_b = self.env["stock.quant"].with_company(self.company_b)._update_available_quantity(
            product_b, self.warehouse_b.lot_stock_id, 2.0
        )
        self.assertTrue(qty_b)
        picking_b = self._create_picking(
            self.warehouse_b.out_type_id,
            self.warehouse_b.lot_stock_id,
            customer_loc,
            product_b,
            1.0,
            partner=self.customer,
        )
        self.assertEqual(picking_b.company_id, self.company_b)
        report_manager = self.Report.with_user(manager)
        only_a = report_manager.with_context(allowed_company_ids=[self.company_a.id]).search([])
        self.assertIn(picking_a.id, only_a.mapped("picking_id").ids)
        self.assertNotIn(picking_b.id, only_a.mapped("picking_id").ids)
        only_b = report_manager.with_context(allowed_company_ids=[self.company_b.id]).search([])
        self.assertIn(picking_b.id, only_b.mapped("picking_id").ids)
        self.assertNotIn(picking_a.id, only_b.mapped("picking_id").ids)
        both = report_manager.with_context(
            allowed_company_ids=[self.company_a.id, self.company_b.id]
        ).search([])
        self.assertIn(picking_a.id, both.mapped("picking_id").ids)
        self.assertIn(picking_b.id, both.mapped("picking_id").ids)
        with self.assertRaises(AccessError):
            report_manager.with_context(allowed_company_ids=[self.company_a.id]).browse(
                only_b[:1].id
            ).read(["picking_name"])
        # Standard stock users have no report access; managers have read access
        self.assertFalse(self.env["ir.access"].search([
            ("model_id.model", "=", "stock.report"),
            ("group_id", "=", self.env.ref("stock.group_stock_user").id),
        ]))
        self.assertTrue(self.env["ir.access"].search([
            ("model_id.model", "=", "stock.report"),
            ("group_id", "=", self.env.ref("stock.group_stock_manager").id),
            ("for_read", "=", True),
        ]))
