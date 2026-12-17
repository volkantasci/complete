# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta  # stock-ent

from odoo import Command, fields  # stock-ent
from odoo.exceptions import AccessError  # stock-ent
from odoo.tests import TransactionCase, new_test_user, tagged  # stock-ent


@tagged("post_install", "-at_install")
class TestStockEnterprise(TransactionCase):  # stock-ent
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company  # stock-ent
        cls.company_b = cls.env["res.company"].create({"name": "Warehouse Analysis Company B"})
        cls.warehouse_a = cls.env["stock.warehouse"].search(  # stock-ent
            [("company_id", "=", cls.company_a.id)], limit=1  # stock-ent
        )
        if not cls.warehouse_a:
            cls.warehouse_a = cls.env["stock.warehouse"].create(  # stock-ent
                {"name": "Analysis Warehouse A", "code": "AWA", "company_id": cls.company_a.id}
            )
        cls.warehouse_b = cls.env["stock.warehouse"].search(  # stock-ent
            [("company_id", "=", cls.company_b.id)], limit=1  # stock-ent
        )
        if not cls.warehouse_b:
            cls.warehouse_b = cls.env["stock.warehouse"].create(  # stock-ent
                {"name": "Analysis Warehouse B", "code": "AWB", "company_id": cls.company_b.id}
            )
        cls.customer = cls.env["res.partner"].create(  # stock-ent
            {"name": "Analysis Customer", "partner_latitude": 41.01, "partner_longitude": 28.97}
        )
        cls.vendor = cls.env["res.partner"].create(  # stock-ent
            {"name": "Analysis Vendor", "partner_latitude": 39.92, "partner_longitude": 32.85}
        )
        cls.category = cls.env["product.category"].create({"name": "Analysis Goods"})  # stock-ent
        cls.second_category = cls.env["product.category"].create({"name": "Analysis Supplies"})
        cls.storable = cls.env["product.product"].create(  # stock-ent
            {
                "name": "Tracked Analysis Item",  # stock-ent
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.category.id,  # stock-ent
            }
        )
        cls.storable_b = cls.env["product.product"].create(  # stock-ent
            {
                "name": "Tracked Supply Item",  # stock-ent
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.second_category.id,  # stock-ent
            }
        )
        cls.non_storable = cls.env["product.product"].create(  # stock-ent
            {"name": "Service Analysis Item", "type": "service"}  # stock-ent
        )
        cls.Report = cls.env["stock.report"]  # stock-ent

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
            "picking_type_id": picking_type.id,  # stock-ent
            "location_id": source.id,
            "location_dest_id": destination.id,  # stock-ent
            "company_id": picking_type.company_id.id,  # stock-ent
            "move_ids": [
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": qty,
                        "location_id": source.id,
                        "location_dest_id": destination.id,  # stock-ent
                        "company_id": picking_type.company_id.id,  # stock-ent
                    }
                )
            ],
        }
        if partner:
            vals["partner_id"] = partner.id  # stock-ent
        if origin:
            vals["origin"] = origin
        picking = self.env["stock.picking"].create(vals)  # stock-ent
        picking.action_confirm()
        if validate:
            done = qty if done_qty is None else done_qty  # stock-ent
            picking.move_ids.quantity = done  # stock-ent
            action = picking.button_validate()  # stock-ent
            if (
                isinstance(action, dict)
                and action.get("res_model") == "stock.backorder.confirmation"  # stock-ent
            ):
                wizard = self.env["stock.backorder.confirmation"].with_context(  # stock-ent
                    **action.get("context", {})  # stock-ent
                ).create({})
                wizard.process()
        return picking

    def _backdate(self, picking, scheduled_days_ago, created_days_ago, done_days_ago):  # stock-ent
        self.env.flush_all()
        now = fields.Datetime.now()  # stock-ent
        scheduled = now - timedelta(days=scheduled_days_ago)  # stock-ent
        created = now - timedelta(days=created_days_ago)  # stock-ent
        done = now - timedelta(days=done_days_ago)  # stock-ent
        self.env.cr.execute(
            """
            UPDATE stock_picking
               SET scheduled_date = %s, create_date = %s, date_done = %s
             WHERE id = %s
            """,
            (scheduled, created, done, picking.id),  # stock-ent
        )
        self.env.cr.execute(
            "UPDATE stock_move SET date = %s WHERE picking_id = %s",  # stock-ent
            (done, picking.id),
        )
        self.env.invalidate_all()
        return scheduled, created, done  # stock-ent

    def _done_moves(self, **domain):  # stock-ent
        return self.Report.search([("picking_id.state", "=", "done"), *domain.items()])  # stock-ent

    def test_install(self):
        module = self.env["ir.module.module"].search([("name", "=", "stock_enterprise")])
        self.assertEqual(module.state, "installed")  # stock-ent

    def test_a1_dependency_graph_and_views_loaded(self):  # stock-ent
        self.assertEqual(self.env.ref("stock.model_stock_picking").model, "stock.picking")
        for name in ("web_cohort", "web_map"):  # stock-ent
            module = self.env["ir.module.module"].search([("name", "=", name)])  # stock-ent
            self.assertEqual(module.state, "installed", name)  # stock-ent
        self.assertEqual(self.Report._name, "stock.report")  # stock-ent
        self.assertIn("graph", self.Report.get_views([(False, "graph")])["views"])  # stock-ent
        self.assertIn("pivot", self.Report.get_views([(False, "pivot")])["views"])  # stock-ent
        self.assertIn("cohort", self.Report.get_views([(False, "cohort")])["views"])  # stock-ent
        self.assertIn("list", self.Report.get_views([(False, "list")])["views"])  # stock-ent
        self.assertIn("form", self.Report.get_views([(False, "form")])["views"])  # stock-ent
        menu = self.env.ref("stock_enterprise.stock_dashboard_menuitem")  # stock-ent
        self.assertEqual(menu.parent_id, self.env.ref("stock.menu_warehouse_report"))  # stock-ent
        self.assertEqual(menu.sequence, 300)  # stock-ent
        self.assertIn(self.env.ref("base.group_no_one"), menu.group_ids)  # stock-ent
        action = self.env.ref("stock_enterprise.stock_report_action_performance")  # stock-ent
        self.assertEqual(action.name, "Warehouse Analysis")  # stock-ent
        self.assertEqual(action.res_model, "stock.report")  # stock-ent
        self.assertEqual(action.view_mode, "graph,pivot,cohort,list,form")  # stock-ent
        self.assertIn("search_default_done_deliveries", action.context)  # stock-ent
        self.assertIn("search_default_filter_date_done", action.context)  # stock-ent
        self.assertIn("picking_type_code", action.domain)  # stock-ent

    def test_a8_report_excludes_non_storable_and_computes_metrics(self):  # stock-ent
        customer_loc = self.env.ref("stock.stock_location_customers")  # stock-ent
        supplier_loc = self.env.ref("stock.stock_location_suppliers")  # stock-ent
        stock_loc = self.warehouse_a.lot_stock_id  # stock-ent
        self.env["stock.quant"]._update_available_quantity(self.storable, stock_loc, 10.0)
        delivery = self._create_picking(  # stock-ent
            self.warehouse_a.out_type_id,  # stock-ent
            stock_loc,
            customer_loc,
            self.storable,
            2.0,
            partner=self.customer,
            origin="SO-ANALYSIS-1",
        )
        self.assertEqual(delivery.state, "done")  # stock-ent
        scheduled, created, done = self._backdate(delivery, 5.0, 7.0, 2.0)  # stock-ent
        delay_days = (done - scheduled).total_seconds() / 86400.0  # stock-ent
        cycle_days = (done - created).total_seconds() / 86400.0  # stock-ent
        rows = self.Report.search([("picking_id", "=", delivery.id)])  # stock-ent
        self.assertEqual(len(rows), 1)  # stock-ent
        row = rows[0]
        self.assertAlmostEqual(row.delay, round(delay_days, 2), places=2)  # stock-ent
        self.assertAlmostEqual(row.cycle_time, round(cycle_days, 2), places=2)  # stock-ent
        self.assertTrue(row.is_late)  # stock-ent
        self.assertFalse(row.is_backorder)  # stock-ent
        self.assertEqual(row.picking_type_code, "outgoing")  # stock-ent
        self.assertEqual(row.operation_type_id, self.warehouse_a.out_type_id)  # stock-ent
        self.assertEqual(row.partner_id, self.customer)  # stock-ent
        self.assertEqual(row.product_id, self.storable)  # stock-ent
        self.assertEqual(row.categ_id, self.category)  # stock-ent
        self.assertEqual(row.company_id, self.company_a)  # stock-ent
        self.assertEqual(row.picking_name, delivery.name)  # stock-ent
        self.assertEqual(row.reference, delivery.name)  # stock-ent
        self.assertEqual(row.state, "done")  # stock-ent
        self.assertEqual(row.product_qty, 2.0)  # stock-ent
        self.assertEqual(row.display_name, f"{delivery.name} - {self.storable.display_name}")
        # On-time deliveries are not late
        receipt = self._create_picking(  # stock-ent
            self.warehouse_a.in_type_id,  # stock-ent
            supplier_loc,
            stock_loc,
            self.storable,
            4.0,
            partner=self.vendor,
        )
        self._backdate(receipt, 1.0, 3.0, 2.0)  # stock-ent
        receipt_row = self.Report.search([("picking_id", "=", receipt.id)])  # stock-ent
        self.assertEqual(len(receipt_row), 1)  # stock-ent
        self.assertFalse(receipt_row.is_late)  # stock-ent
        self.assertLess(receipt_row.delay, 0.0)  # stock-ent
        self.assertEqual(receipt_row.picking_type_code, "incoming")  # stock-ent
        # Backorder flag comes from the transfer link
        backorder_picking = self.env["stock.picking"].create(  # stock-ent
            {
                "picking_type_id": self.warehouse_a.out_type_id.id,  # stock-ent
                "location_id": stock_loc.id,  # stock-ent
                "location_dest_id": customer_loc.id,  # stock-ent
                "backorder_id": delivery.id,  # stock-ent
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.storable.id,  # stock-ent
                            "product_uom_qty": 1.0,
                            "location_id": stock_loc.id,  # stock-ent
                            "location_dest_id": customer_loc.id,  # stock-ent
                            "company_id": self.company_a.id,  # stock-ent
                        }
                    )
                ],
            }
        )
        backorder_row = self.Report.search([("picking_id", "=", backorder_picking.id)])  # stock-ent
        self.assertEqual(len(backorder_row), 1)  # stock-ent
        self.assertTrue(backorder_row.is_backorder)  # stock-ent
        self.assertFalse(backorder_row.is_late)  # stock-ent
        self.assertFalse(backorder_row.date_done)  # stock-ent
        # Internal transfers and a second category are reported too
        internal_loc = self.warehouse_a.lot_stock_id  # stock-ent
        internal_dest = self.env["stock.location"].search(  # stock-ent
            [("usage", "=", "internal"), ("company_id", "=", self.company_a.id),  # stock-ent
             ("id", "!=", internal_loc.id)],  # stock-ent
            limit=1,
        )
        if not internal_dest:
            internal_dest = self.env["stock.location"].create(  # stock-ent
                {
                    "name": "Analysis Internal Shelf",  # stock-ent
                    "usage": "internal",
                    "location_id": internal_loc.id,  # stock-ent
                    "company_id": self.company_a.id,  # stock-ent
                }
            )
        self.env["stock.quant"]._update_available_quantity(self.storable_b, internal_loc, 3.0)
        internal = self._create_picking(  # stock-ent
            self.warehouse_a.int_type_id,  # stock-ent
            internal_loc,
            internal_dest,
            self.storable_b,
            1.0,
            partner=self.customer,
        )
        internal_row = self.Report.search([("picking_id", "=", internal.id)])  # stock-ent
        self.assertEqual(len(internal_row), 1)  # stock-ent
        self.assertEqual(internal_row.picking_type_code, "internal")  # stock-ent
        self.assertEqual(internal_row.categ_id, self.second_category)  # stock-ent
        self.assertEqual(internal_row.operation_type_id, self.warehouse_a.int_type_id)  # stock-ent
        # Non-storable products never appear in the report
        service_picking = self._create_picking(  # stock-ent
            self.warehouse_a.out_type_id,  # stock-ent
            stock_loc,
            customer_loc,
            self.non_storable,
            1.0,
            partner=self.customer,
        )
        self.assertFalse(self.Report.search([("picking_id", "=", service_picking.id)]))  # stock-ent
        # Grouped averages work for the pivot and graph measures
        groups = self.Report._read_group(  # stock-ent
            [("picking_id", "in", (delivery | receipt | backorder_picking).ids)],  # stock-ent
            ["operation_type_id"],
            ["cycle_time:avg", "delay:avg"],  # stock-ent
        )
        self.assertTrue(groups)

    def test_a8_partial_delivery_backorder_is_flagged(self):  # stock-ent
        customer_loc = self.env.ref("stock.stock_location_customers")  # stock-ent
        stock_loc = self.warehouse_a.lot_stock_id  # stock-ent
        self.env["stock.quant"]._update_available_quantity(self.storable, stock_loc, 6.0)
        partial = self._create_picking(  # stock-ent
            self.warehouse_a.out_type_id,  # stock-ent
            stock_loc,
            customer_loc,
            self.storable,
            3.0,
            partner=self.customer,
            done_qty=1.0,
        )
        self.assertTrue(partial.backorder_ids)  # stock-ent
        self.assertEqual(partial.state, "done")  # stock-ent
        backorder = partial.backorder_ids  # stock-ent
        rows = self.Report.search([("picking_id", "=", backorder.id)])  # stock-ent
        self.assertTrue(rows)
        self.assertTrue(all(row.is_backorder for row in rows))  # stock-ent

    def test_a8_view_architectures_and_transfer_actions(self):  # stock-ent
        search_arch = self.Report.get_views([(False, "search")])["views"]["search"]["arch"]
        for name in ("done", "done_deliveries", "done_receipts", "filter_date_done"):  # stock-ent
            self.assertIn(name, search_arch)  # stock-ent
        self.assertIn('date="date_done"', search_arch)  # stock-ent
        self.assertIn('default_period="month"', search_arch)  # stock-ent
        graph_arch = self.Report.get_views([(False, "graph")])["views"]["graph"]["arch"]
        self.assertIn("date_done", graph_arch)  # stock-ent
        self.assertIn("cycle_time", graph_arch)  # stock-ent
        self.assertIn("delay", graph_arch)  # stock-ent
        pivot_arch = self.Report.get_views([(False, "pivot")])["views"]["pivot"]["arch"]
        self.assertIn("operation_type_id", pivot_arch)  # stock-ent
        self.assertIn("categ_id", pivot_arch)  # stock-ent
        cohort_arch = self.Report.get_views([(False, "cohort")])["views"]["cohort"]["arch"]
        self.assertIn("creation_date", cohort_arch)  # stock-ent
        self.assertIn("date_done", cohort_arch)  # stock-ent
        self.assertIn('interval="day"', cohort_arch)  # stock-ent
        self.assertIn('mode="churn"', cohort_arch)  # stock-ent
        perf_action = self.env.ref("stock_enterprise.stock_report_action_performance")  # stock-ent
        self.assertIn("cohort", perf_action.view_mode.split(","))  # stock-ent
        for xmlid in (
            "stock.action_picking_tree_waiting",  # stock-ent
            "stock.action_picking_tree_all",  # stock-ent
            "stock.action_picking_tree_late",  # stock-ent
            "stock.stock_picking_action_picking_type",  # stock-ent
            "stock.action_picking_tree_ready",  # stock-ent
        ):
            action = self.env.ref(xmlid)  # stock-ent
            self.assertEqual(action.view_mode, "list,kanban,form,calendar,map", xmlid)  # stock-ent
        map_view = self.env.ref("stock_enterprise.stock_map_view")  # stock-ent
        self.assertEqual(map_view.type, "map")  # stock-ent
        self.assertEqual(map_view.priority, 3)  # stock-ent
        self.assertEqual(map_view.model, "stock.picking")  # stock-ent
        arch = map_view.arch_db
        self.assertIn('res_partner="partner_id"', arch)  # stock-ent
        self.assertIn('hide_address="1"', arch)  # stock-ent
        self.assertIn('js_class="stock_map"', arch)  # stock-ent
        self.assertIn('name="name"', arch)  # stock-ent
        self.assertIn('name="scheduled_date"', arch)  # stock-ent
        move_view = self.env.ref("stock_enterprise.stock_enterprise_move_tree_view")  # stock-ent
        self.assertEqual(move_view.priority, 1000)  # stock-ent
        self.assertIn('create="0"', move_view.arch_db)  # stock-ent
        self.assertIn('delete="0"', move_view.arch_db)  # stock-ent
        for fname in ("date", "reference", "product_id", "company_id", "product_uom_qty", "uom_id"):
            self.assertIn(fname, move_view.arch_db)  # stock-ent

    def test_q2_settings_whatsapp_guard(self):  # stock-ent
        company = self.env["res.company"].create({"name": "WhatsApp Setting Company"})  # stock-ent
        company.write({"stock_text_confirmation": True, "stock_confirmation_type": "whatsapp"})
        self.assertEqual(company.stock_confirmation_type, "whatsapp")  # stock-ent
        company_selection = self.env["res.company"].fields_get(  # stock-ent
            ["stock_confirmation_type"]  # stock-ent
        )["stock_confirmation_type"]["selection"]  # stock-ent
        self.assertIn("whatsapp", dict(company_selection))  # stock-ent
        settings_selection = self.env["res.config.settings"].fields_get(  # stock-ent
            ["stock_confirmation_type"]  # stock-ent
        )["stock_confirmation_type"]["selection"]  # stock-ent
        self.assertIn("whatsapp", dict(settings_selection))  # stock-ent
        whatsapp_module = (
            self.env["ir.module.module"].sudo().search([("name", "=", "whatsapp_stock")])
        )
        self.assertFalse(whatsapp_module, "whatsapp_stock must stay out of scope")  # stock-ent
        settings = self.env["res.config.settings"].create(  # stock-ent
            {
                "company_id": company.id,
                "stock_text_confirmation": True,  # stock-ent
                "stock_confirmation_type": "whatsapp",  # stock-ent
            }
        )
        settings._onchange_stock_confirmation_fields()  # stock-ent
        self.assertFalse(settings.module_whatsapp_stock)  # stock-ent
        settings.execute()
        self.assertEqual(company.stock_confirmation_type, "whatsapp")  # stock-ent
        arch = self.env["res.config.settings"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn("se_whatsapp_confirmation_notice", arch)  # stock-ent
        self.assertIn("module_whatsapp_stock", arch)  # stock-ent

    def test_a10_rbac_and_multi_company_scope(self):  # stock-ent
        manager = new_test_user(
            self.env,
            login="se_report_manager",  # stock-ent
            groups="base.group_user,stock.group_stock_manager",  # stock-ent
            company_id=self.company_a.id,  # stock-ent
            company_ids=[Command.set([self.company_a.id, self.company_b.id])],  # stock-ent
        )
        stock_user = new_test_user(  # stock-ent
            self.env,
            login="se_report_user",
            groups="base.group_user,stock.group_stock_user",  # stock-ent
            company_id=self.company_a.id,  # stock-ent
            company_ids=[Command.set([self.company_a.id])],  # stock-ent
        )
        with self.assertRaises(AccessError):  # stock-ent
            self.Report.with_user(stock_user).search([])  # stock-ent
        # Create one picking in each company
        customer_loc = self.env.ref("stock.stock_location_customers")  # stock-ent
        product_b = self.env["product.product"].with_company(self.company_b).create(  # stock-ent
            {
                "name": "Tracked Company B Item",  # stock-ent
                "type": "consu",
                "is_storable": True,
                "categ_id": self.category.id,  # stock-ent
                "company_id": self.company_b.id,  # stock-ent
            }
        )
        picking_a = self._create_picking(  # stock-ent
            self.warehouse_a.out_type_id,  # stock-ent
            self.warehouse_a.lot_stock_id,  # stock-ent
            customer_loc,
            self.storable,
            1.0,
            partner=self.customer,
        )
        qty_b = self.env["stock.quant"].with_company(self.company_b)._update_available_quantity(
            product_b, self.warehouse_b.lot_stock_id, 2.0  # stock-ent
        )
        self.assertTrue(qty_b)
        picking_b = self._create_picking(  # stock-ent
            self.warehouse_b.out_type_id,  # stock-ent
            self.warehouse_b.lot_stock_id,  # stock-ent
            customer_loc,
            product_b,
            1.0,
            partner=self.customer,
        )
        self.assertEqual(picking_b.company_id, self.company_b)  # stock-ent
        report_manager = self.Report.with_user(manager)  # stock-ent
        only_a = report_manager.with_context(allowed_company_ids=[self.company_a.id]).search([])
        self.assertIn(picking_a.id, only_a.mapped("picking_id").ids)  # stock-ent
        self.assertNotIn(picking_b.id, only_a.mapped("picking_id").ids)  # stock-ent
        only_b = report_manager.with_context(allowed_company_ids=[self.company_b.id]).search([])
        self.assertIn(picking_b.id, only_b.mapped("picking_id").ids)  # stock-ent
        self.assertNotIn(picking_a.id, only_b.mapped("picking_id").ids)  # stock-ent
        both = report_manager.with_context(  # stock-ent
            allowed_company_ids=[self.company_a.id, self.company_b.id]  # stock-ent
        ).search([])
        self.assertIn(picking_a.id, both.mapped("picking_id").ids)  # stock-ent
        self.assertIn(picking_b.id, both.mapped("picking_id").ids)  # stock-ent
        with self.assertRaises(AccessError):  # stock-ent
            report_manager.with_context(allowed_company_ids=[self.company_a.id]).browse(
                only_b[:1].id
            ).read(["picking_name"])
        # Standard stock users have no report access; managers have read access
        self.assertFalse(self.env["ir.access"].search([  # stock-ent
            ("model_id.model", "=", "stock.report"),  # stock-ent
            ("group_id", "=", self.env.ref("stock.group_stock_user").id),  # stock-ent
        ]))
        self.assertTrue(self.env["ir.access"].search([  # stock-ent
            ("model_id.model", "=", "stock.report"),  # stock-ent
            ("group_id", "=", self.env.ref("stock.group_stock_manager").id),  # stock-ent
            ("for_read", "=", True),
        ]))
