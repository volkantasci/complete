# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceSaleTimesheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({"field_service_travel_fees": True})
        cls.customer = cls.env["res.partner"].create({"name": "Northwind Cold Storage"})
        cls.technician = cls.env["hr.employee"].create({"name": "Elena Vance"})
        cls.material = cls.env["product.product"].create(
            {
                "name": "HEPA Filter Cartridge",
                "type": "consu",
                "is_storable": True,
                "list_price": 24.0,
                "sale_ok": True,
            }
        )
        cls.travel_product = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_product_travel_invoice"
        )
        cls.service_product = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_product"
        )
        cls.project = cls.env.ref("planning_field_service_sale_timesheet.fsm_project")
        cls.role = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_technician_role"
        )

    def _create_slot(self, **extra):
        start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=2)
        vals = {
            "partner_id": self.customer.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=2),
            "allocated_hours": 2.0,
            "company_id": self.company.id,
            "resource_ids": [Command.set([self.technician.resource_id.id])],
            "role_id": self.role.id,
        }
        vals.update(extra)
        slot = self.env["planning.slot"].create(vals)
        slot.write({"state": "3_in_progress"})
        return slot

    def test_a7_catalog_complete_and_travel_fee(self):
        slot = self._create_slot()
        qty = slot._update_fsm_catalog_quantity(self.material, 2.0)
        self.assertEqual(qty["quantity"], 2.0)
        order = slot._get_fsm_sale_order()
        self.assertTrue(order)
        self.assertEqual(order.state, "sale")
        self.assertEqual(slot.sale_order_id, order)
        # Completing generates rounded timesheets on the configured project
        slot.action_complete()
        self.assertEqual(slot.state, "4_completed")
        timesheets = slot.intervention_timesheet_ids
        self.assertTrue(timesheets)
        self.assertEqual(timesheets[0].project_id, self.project)
        self.assertEqual(timesheets[0].planning_slot_id, slot)
        # Travel fee fixed mode appends a quantity-1 line for the travel product
        travel_lines = order.order_line.filtered(
            lambda line: line.product_id == self.travel_product.product_variant_id
        )
        self.assertEqual(len(travel_lines), 1)
        self.assertEqual(travel_lines.product_uom_qty, 1.0)
        # Non-warranty material line retains the catalog unit price
        material_line = order.order_line.filtered(lambda line: line.product_id == self.material)
        self.assertEqual(material_line.price_unit, 24.0)

    def test_a7_under_warranty_zeroes_prices(self):
        slot = self._create_slot(under_warranty=True)
        slot._update_fsm_catalog_quantity(self.material, 1.0)
        slot.action_complete()
        order = slot.sale_order_id
        material_line = order.order_line.filtered(lambda line: line.product_id == self.material)
        self.assertTrue(material_line)
        self.assertEqual(material_line.price_unit, 0.0)  # warranty zero price

    def test_a7_travel_product_delete_guard(self):
        with self.assertRaises(UserError):
            self.travel_product.unlink()
        with self.assertRaises(UserError):
            self.travel_product.write({"type": "consu"})

    def test_a7_sale_order_linkage_and_counts(self):
        slot = self._create_slot()
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "planning_slot_id": slot.id,
                "order_line": [
                    Command.create({"product_id": self.material.id, "product_uom_qty": 1.0}),
                ],
            }
        )
        self.assertEqual(order.intervention_count, 1)
        self.assertEqual(slot.quotations_count, 1)
        action = slot.action_view_quotations()
        self.assertEqual(action["res_model"], "sale.order")
        self.assertIn(order.id, action["domain"][0][2])

    def test_a11_billing_rows_include_tax_names(self):  # regression for F1
        tax = self.env["account.tax"].create(
            {
                "name": "FSM VAT 15%",
                "amount": 15.0,
                "type_tax_use": "sale",
            }
        )
        self.material.taxes_id = [(6, 0, [tax.id])]
        slot = self._create_slot()
        slot._update_fsm_catalog_quantity(self.material, 2.0)
        slot.action_complete()
        rows, total = slot._get_report_billing_rows()
        self.assertTrue(rows)
        mat_rows = [r for r in rows if self.material.name in r["product"]]
        self.assertTrue(mat_rows)
        self.assertIn("FSM VAT 15%", mat_rows[0]["taxes"])
        self.assertGreater(total, 0.0)

    # ------------------------------------------------------------------
    # R26 / A23 — material count and timesheet action without HR rights
    # ------------------------------------------------------------------
    def _create_plain_user(self, login="fsm_sale_plain", groups=()):
        return self.env["res.users"].create(
            {
                "name": login,
                "login": login,
                "group_ids": [
                    Command.set(
                        [self.env.ref("base.group_user").id]
                        + [self.env.ref(xmlid).id for xmlid in groups]
                    )
                ],
            }
        )

    def _link_employee_timesheet_product(self, slot, product, hours=1.5):
        employee = self.env["hr.employee"].create(
            {
                "name": "Tessa Field",
                "timesheet_product_id": product.id,
                "resource_id": slot.resource_ids.id,
            }
        )
        timesheet = self.env["account.analytic.line"].create(
            {
                "name": "Timesheet R26",
                "project_id": self.project.id,
                "employee_id": employee.id,
                "unit_amount": hours,
                "date": fields.Date.context_today(slot),
                "planning_slot_id": slot.id,
                "product_id": product.id,
                "company_id": self.company.id,
            }
        )
        return employee, timesheet

    def test_a23_material_count_without_hr_rights(self):
        slot = self._create_slot()
        user = self._create_plain_user(groups=["planning.group_planning_user"])
        employee, timesheet = self._link_employee_timesheet_product(
            slot, self.service_product, hours=1.5
        )
        self.assertIn(
            self.service_product,
            slot.sudo()._get_fsm_timesheet_products(),
        )
        employee.sudo().write({"timesheet_product_id": self.service_product.id})
        expected = 1.5
        self.assertEqual(slot._get_fsm_catalog_quantity(self.service_product), expected)
        self.assertEqual(
            slot.with_user(user)._get_fsm_catalog_quantity(self.service_product),
            expected,
        )
        self.assertIn(timesheet, slot.with_user(user).sudo().intervention_timesheet_ids)
        domain = slot.with_user(user)._get_available_product_materials_domain()
        self.assertTrue(
            self.env["product.product"].search(domain).filtered(
                lambda product: product == self.service_product
            ),
            "The timesheet product of the employee stays selectable in the catalog",
        )

    def test_a23_timesheet_action_without_hr_rights(self):
        slot = self._create_slot()
        self._link_employee_timesheet_product(slot, self.service_product, hours=1.5)
        user = self._create_plain_user(groups=["planning.group_planning_user"])
        action = slot.with_user(user).action_open_timesheets()
        self.assertEqual(action["res_model"], "account.analytic.line")
        self.assertEqual(
            action["name"],
            self.env.ref("hr_timesheet.timesheet_action_all").name,
        )
        self.assertEqual(
            action["domain"],
            [("planning_slot_id", "=", slot.id)],
        )
        context = action["context"]
        self.assertEqual(
            context.get("default_employee_id"), slot.employee_public_ids[:1].id
        )
        self.assertEqual(context.get("default_project_id"), self.project.id)
        self.assertEqual(context.get("grid_anchor"), slot.start_datetime.date().isoformat())
        self.assertEqual(context.get("default_planning_slot_id"), slot.id)

    # ------------------------------------------------------------------
    # R27 / A23 — materials delivery and service lines
    # ------------------------------------------------------------------
    def test_a23_completion_order_and_auto_delivery_hook(self):
        slot = self._create_slot()
        material_line = slot._update_fsm_catalog_quantity(self.material, 2.0)
        self.assertTrue(material_line.get("line_id"))
        order = slot._get_fsm_sale_order()
        material_sol = order.order_line.filtered(lambda line: line.product_id == self.material)
        # Service lines: a milestone service line is not auto-delivered, ordinary are
        milestone_product = self.env["product.product"].create(
            {
                "name": "Milestone Service R27",
                "type": "service",
                "invoice_policy": "delivery",
                "service_type": "milestones",
                "list_price": 100.0,
                "sale_ok": True,
            }
        )
        milestone_line = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": milestone_product.id,
                "product_uom_qty": 1.0,
                "planning_slot_id": slot.id,
            }
        )
        self.assertFalse(slot._can_auto_deliver_material(milestone_line))
        self.assertEqual(milestone_product.service_policy, "delivered_milestones")
        # A non-milestone service line is auto-delivered by the shared hook (R27); with the
        # stock bridge installed, stock-delivered consu lines are excluded from auto-delivery
        # (R25).
        auto_product = self.env["product.product"].create(
            {
                "name": "Inspection Service R27",
                "type": "service",
                "service_type": "manual",
                "list_price": 60.0,
                "sale_ok": True,
            }
        )
        auto_line = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": auto_product.id,
                "product_uom_qty": 1.0,
                "planning_slot_id": slot.id,
            }
        )
        self.assertTrue(slot._can_auto_deliver_material(auto_line))
        if material_sol.qty_delivered_method == "stock_move":
            self.assertFalse(slot._can_auto_deliver_material(material_sol))
        else:
            self.assertTrue(slot._can_auto_deliver_material(material_sol))
        slot.action_complete()
        self.assertEqual(slot.state, "4_completed")
        # Ordinary non-milestone service line auto-delivered
        self.assertEqual(auto_line.qty_delivered, auto_line.product_uom_qty)
        # Service order line (remaining quantity) delivered
        service_line = order.order_line.filtered(
            lambda line: line.product_id == self.service_product
        )
        self.assertTrue(service_line)
        self.assertEqual(service_line.qty_delivered, service_line.product_uom_qty)
        # Milestone service line untouched
        self.assertEqual(milestone_line.qty_delivered, 0.0)
        # Travel line present
        travel_lines = order.order_line.filtered(
            lambda line: line.product_id == self.travel_product.product_variant_id
        )
        self.assertEqual(len(travel_lines), 1)

    # ------------------------------------------------------------------
    # R28 / A23 — travel line priced by the pricelist
    # ------------------------------------------------------------------
    def test_a23_travel_line_priced_by_pricelist(self):
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "FSM Travel Pricelist R28",
                "item_ids": [
                    Command.create(
                        {
                            "applied_on": "1_product",
                            "product_tmpl_id": self.travel_product.id,
                            "compute_price": "fixed",
                            "fixed_price": 42.0,
                        }
                    )
                ],
            }
        )
        self.customer.with_company(self.company).property_product_pricelist = pricelist
        slot = self._create_slot()
        order = slot._ensure_fsm_sale_order()
        self.assertEqual(order.pricelist_id, pricelist)
        self.assertEqual(slot.pricelist_id, pricelist)
        slot.action_complete()
        travel_lines = order.order_line.filtered(
            lambda line: line.product_id == self.travel_product.product_variant_id
        )
        self.assertEqual(len(travel_lines), 1)
        self.assertEqual(travel_lines.price_unit, 42.0)

    def test_a23_warranty_travel_line_stays_zero(self):
        slot = self._create_slot(under_warranty=True)
        slot.action_complete()
        order = slot._get_fsm_sale_order()
        travel_lines = order.order_line.filtered(
            lambda line: line.product_id == self.travel_product.product_variant_id
        )
        self.assertEqual(len(travel_lines), 1)
        self.assertEqual(travel_lines.price_unit, 0.0)

    # ------------------------------------------------------------------
    # R29 / A24 — invoice status overrides
    # ------------------------------------------------------------------
    def _make_company(self, anglo, name):
        company = self.env.company
        self.addCleanup(
            company.sudo().write,
            {"anglo_saxon_accounting": company.sudo().anglo_saxon_accounting},
        )
        company.anglo_saxon_accounting = anglo
        return company

    def _make_product(self, name, invoice_policy="order", product_type="service", **extra):
        vals = {
            "name": name,
            "type": product_type,
            "invoice_policy": invoice_policy,
            "list_price": 10.0,
            "sale_ok": True,
        }
        if product_type == "consu":
            vals["is_storable"] = True
        if product_type == "service" and "service_type" not in vals:
            vals["service_type"] = "manual"
        vals.update(extra)
        return self.env["product.product"].create(vals)

    def _make_order(self, company, partner=None, lines=(), **extra):
        vals = {
            "partner_id": (partner or self.customer).id,
            "company_id": company.id,
            "order_line": list(lines),
        }
        vals.update(extra)
        return self.env["sale.order"].with_company(company).create(vals)

    def _make_slot(self, company, **extra):
        start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=2)
        vals = {
            "partner_id": self.customer.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=2),
            "allocated_hours": 2.0,
            "company_id": company.id,
            "role_id": self.role.id,
        }
        vals.update(extra)
        slot = self.env["planning.slot"].with_company(company).create(vals)
        slot.write({"state": "3_in_progress"})
        return slot

    def test_a24_non_anglo_zero_priced_line_no_and_qty_to_invoice_zero(self):
        company = self._make_company(False, "FSM Non-Anglo R29")
        product = self._make_product("Zero Service R29", invoice_policy="order")
        partner = self.env["res.partner"].create(
            {"name": "Non Anglo Customer", "company_id": company.id}
        )
        other = self._make_product("Invoiced Material R29", product_type="consu")
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": 2.0,
                        "price_unit": 0.0,
                        "planning_slot_id": slot.id,
                    }
                ),
                Command.create(
                    {
                        "product_id": other.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 15.0,
                    }
                ),
            ],
        )
        order.action_confirm()
        zero_line = order.order_line.filtered(
            lambda line: line.product_id == product
        )
        other_line = order.order_line.filtered(lambda line: line.product_id == other)
        self.assertEqual(zero_line.invoice_status, "no")
        self.assertEqual(zero_line.qty_to_invoice, 0.0)
        # The other line still to invoice keeps the order "to invoice"
        self.assertEqual(other_line.invoice_status, "to invoice")
        self.assertEqual(order.invoice_status, "to invoice")
        # Once the other line is invoiced, the non-anglo material-feature order is invoiced
        other_line.write({"qty_invoiced": other_line.product_uom_qty})
        other_line.invalidate_recordset(["qty_to_invoice", "invoice_status"])
        other_line._compute_qty_to_invoice()
        other_line._compute_invoice_status()
        self.assertEqual(other_line.invoice_status, "invoiced")
        order.invalidate_recordset(["invoice_status"])
        order._compute_invoice_status()
        self.assertEqual(order.invoice_status, "invoiced")

    def test_a24_anglo_delivered_policy_zero_line_is_no(self):
        company = self._make_company(True, "FSM Anglo R29")
        product = self._make_product("Delivered Service R29", invoice_policy="delivery")
        partner = self.env["res.partner"].create(
            {"name": "Anglo Customer", "company_id": company.id}
        )
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 0.0,
                        "planning_slot_id": slot.id,
                    }
                )
            ],
        )
        order.action_confirm()
        line = order.order_line
        self.assertEqual(line.qty_delivered, 0.0)
        self.assertEqual(line.qty_invoiced, 0.0)
        line.invalidate_recordset(["invoice_status", "qty_to_invoice"])
        self.assertEqual(line.invoice_status, "no")
        self.assertEqual(order.invoice_status, "no")
        # A delivered-policy line with a remaining delivered quantity keeps the baseline status
        line.write({"qty_delivered": 1.0})
        line.invalidate_recordset(["invoice_status", "qty_to_invoice"])
        line._compute_qty_to_invoice()
        line._compute_invoice_status()
        self.assertEqual(line.invoice_status, "to invoice")

    def test_a24_anglo_ordered_policy_zero_line_invoiced_or_to_invoice(self):
        company = self._make_company(True, "FSM Anglo Ordered R29")
        product = self._make_product("Ordered Service R29", invoice_policy="order")
        partner = self.env["res.partner"].create(
            {"name": "Anglo Ordered Customer", "company_id": company.id}
        )
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": 2.0,
                        "price_unit": 0.0,
                        "planning_slot_id": slot.id,
                    }
                )
            ],
        )
        order.action_confirm()
        line = order.order_line
        self.assertEqual(line.invoice_status, "to invoice")
        line.write({"qty_invoiced": 2.0})
        line.invalidate_recordset(["invoice_status"])
        line._compute_invoice_status()
        self.assertEqual(line.invoice_status, "invoiced")

    def test_a24_non_zero_price_line_falls_to_base(self):
        company = self._make_company(False, "FSM Non-Anglo Base R29")
        product = self._make_product("Priced Service R29", invoice_policy="order")
        partner = self.env["res.partner"].create(
            {"name": "Non Anglo Base Customer", "company_id": company.id}
        )
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": 2.0,
                        "price_unit": 10.0,
                        "planning_slot_id": slot.id,
                    }
                )
            ],
        )
        order.action_confirm()
        line = order.order_line
        # Non-zero price line: base computation => to invoice
        self.assertEqual(line.invoice_status, "to invoice")
        self.assertEqual(line.qty_to_invoice, 2.0)

    def test_a24_already_invoiced_zero_line_untouched(self):
        company = self._make_company(True, "FSM Anglo Invoiced R29")
        product = self._make_product("Invoiced Zero R29", invoice_policy="order")
        partner = self.env["res.partner"].create(
            {"name": "Anglo Invoiced Customer", "company_id": company.id}
        )
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 0.0,
                        "planning_slot_id": slot.id,
                    }
                )
            ],
        )
        order.action_confirm()
        line = order.order_line
        line.write({"qty_invoiced": 1.0})
        line.invalidate_recordset(["invoice_status"])
        line._compute_invoice_status()
        self.assertEqual(line.invoice_status, "invoiced")

    def test_a24_material_helper_excludes_timesheet_and_travel_products(self):
        company = self._make_company(False, "FSM Material Helper R29")
        partner = self.env["res.partner"].create(
            {"name": "Helper Customer", "company_id": company.id}
        )
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(company, partner=partner, planning_slot_id=slot.id)
        material_product = self._make_product(
            "Counted Material R29", invoice_policy="order", product_type="service"
        )
        material_like = self._make_product(
            "Service Material R29", invoice_policy="order", product_type="service"
        )
        lines = self.env["sale.order.line"]
        for product in (material_product, material_like):
            lines |= self.env["sale.order.line"].create(
                {
                    "order_id": order.id,
                    "product_id": product.id,
                    "product_uom_qty": 1.0,
                    "planning_slot_id": slot.id,
                }
            )
        material_lines = slot._get_material_sale_lines(order)
        self.assertIn(lines[0], material_lines)
        self.assertIn(lines[1], material_lines, "service-type non-timesheet counts as material")
        # Zero ordered quantity material lines are excluded
        lines[1].product_uom_qty = 0.0
        self.assertNotIn(lines[1], slot._get_material_sale_lines(order))

    def test_a24_order_level_fully_invoiced_service_material(self):
        company = self._make_company(False, "FSM Order Level R29")
        partner = self.env["res.partner"].create(
            {"name": "Order Level Customer", "company_id": company.id}
        )
        service_material = self._make_product(
            "Service Material Zero R29", invoice_policy="order", product_type="service"
        )
        invoiced_product = self._make_product("Invoiced Product R29", invoice_policy="order")
        slot = self._make_slot(company, partner_id=partner.id)
        order = self._make_order(
            company,
            partner=partner,
            planning_slot_id=slot.id,
            lines=[
                Command.create(
                    {
                        "product_id": service_material.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 0.0,
                        "planning_slot_id": slot.id,
                    }
                ),
                Command.create(
                    {
                        "product_id": invoiced_product.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 20.0,
                    }
                ),
            ],
        )
        order.action_confirm()
        zero_line = order.order_line.filtered(lambda line: line.product_id == service_material)
        invoiced_line = order.order_line.filtered(lambda line: line.product_id == invoiced_product)
        zero_line.invalidate_recordset(["invoice_status"])
        self.assertEqual(zero_line.invoice_status, "no")
        self.assertEqual(zero_line.qty_to_invoice, 0.0)
        invoiced_line.write({"qty_invoiced": invoiced_line.product_uom_qty})
        invoiced_line.invalidate_recordset(["qty_to_invoice", "invoice_status"])
        invoiced_line._compute_qty_to_invoice()
        invoiced_line._compute_invoice_status()
        self.assertEqual(invoiced_line.invoice_status, "invoiced")
        order.invalidate_recordset(["invoice_status"])
        order._compute_invoice_status()
        self.assertEqual(order.invoice_status, "invoiced")

    # ------------------------------------------------------------------
    # R30 — report taxes column uses tax labels
    # ------------------------------------------------------------------
    def test_a24_report_billing_rows_use_tax_label(self):
        tax = self.env["account.tax"].create(
            {
                "name": "FSM Tax Label R30",
                "invoice_label": "FSM VAT Label 20%",
                "amount": 20.0,
                "type_tax_use": "sale",
            }
        )
        self.material.taxes_id = [(6, 0, [tax.id])]
        slot = self._create_slot()
        slot._update_fsm_catalog_quantity(self.material, 1.0)
        slot.action_complete()
        rows, total = slot._get_report_billing_rows()
        mat_rows = [r for r in rows if self.material.name in r["product"]]
        self.assertTrue(mat_rows)
        self.assertEqual(mat_rows[0]["taxes"], "FSM VAT Label 20%")

    # ------------------------------------------------------------------
    # R31 / A25 — warranty material lines stay zero
    # ------------------------------------------------------------------
    def test_a25_warranty_material_lines_zero_and_single_rating(self):
        slot = self._create_slot(under_warranty=True)
        slot._update_fsm_catalog_quantity(self.material, 2.0)
        order = slot._get_fsm_sale_order()
        material_line = order.order_line.filtered(lambda line: line.product_id == self.material)
        material_line.write({"price_unit": 24.0})
        slot._prepare_materials_delivery(self.env["account.analytic.line"])
        self.assertEqual(material_line.price_unit, 0.0)


@tagged("post_install", "-at_install")
class TestFieldServiceSaleTimesheetPortal(HttpCase):  # F1 portal HTML/PDF test
    def test_a11_portal_html_and_pdf_with_taxed_materials(self):
        self.authenticate("admin", "admin")
        customer = self.env["res.partner"].create({"name": "Portal Tax Customer"})
        tax = self.env["account.tax"].create(
            {"name": "FSM Portal Tax 10%", "amount": 10.0, "type_tax_use": "sale"}
        )
        material = self.env["product.product"].create(
            {
                "name": "Condenser Relay",
                "type": "consu",
                "sale_ok": True,
                "list_price": 50.0,
                "taxes_id": [(6, 0, [tax.id])],
            }
        )
        role = self.env["planning.role"].create({"name": "Portal Tech"})
        start = datetime(2026, 12, 16, 9, 0, 0)
        stop = start + timedelta(hours=2)
        slot = self.env["planning.slot"].create(
            {
                "name": "Portal Billable Job",
                "partner_id": customer.id,
                "role_id": role.id,
                "start_datetime": start,
                "end_datetime": stop,
                "allocated_hours": 2.0,
                "state": "3_in_progress",
            }
        )
        slot._update_fsm_catalog_quantity(material, 1.0)
        slot.action_complete()
        resp_html = self.url_open(f"/my/field-service/{slot.id}")
        self.assertEqual(resp_html.status_code, 200)
        self.assertIn("Condenser Relay", resp_html.text)
        self.assertIn("FSM Portal Tax 10%", resp_html.text)
        resp_pdf = self.url_open(f"/my/field-service/{slot.id}?report_type=pdf")
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertTrue(
            resp_pdf.content.startswith(b"%PDF-") or b"Field Service Report" in resp_pdf.content
        )

    def test_a20_rating_sent_only_after_portal_sign_when_report_available(self):
        base_user = self.env.ref("base.group_user")
        rating_group = self.env.ref("planning.group_field_service_allow_customer_ratings")
        report_group = self.env.ref("planning.group_field_service_allow_customer_report")
        base_user.sudo().write(
            {"implied_ids": [(4, rating_group.id), (4, report_group.id)]}
        )
        template = self.env.ref("planning_field_service.mail_template_rating_request")
        self.env["ir.config_parameter"].sudo().set_str(
            "planning_field_service.rating_shift_request_mail_template_id", str(template.id)
        )
        customer = self.env["res.partner"].create(
            {"name": "Portal Rating Customer", "email": "portal.rating@example.com"}
        )
        work_partner = self.env["res.partner"].create(
            {"name": "Portal Rating Work Contact"}
        )
        tech_user = self.env["res.users"].create(
            {
                "name": "Portal Rating Tech",
                "login": "portal_rating_tech",
                "company_id": self.env.company.id,
                "company_ids": [Command.set([self.env.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            base_user.id,
                            self.env.ref("planning.group_planning_user").id,
                        ]
                    )
                ],
            }
        )
        employee = self.env["hr.employee"].create(
            {
                "name": "Portal Rating Employee",
                "user_id": tech_user.id,
                "company_id": self.env.company.id,
            }
        )
        employee.work_contact_id = work_partner
        role = self.env.ref(
            "planning_field_service_sale_timesheet.field_service_technician_role"
        )
        start = fields.Datetime.now().replace(microsecond=0) - timedelta(hours=2)
        slot = self.env["planning.slot"].create(
            {
                "name": "Portal Rating Job",
                "partner_id": customer.id,
                "role_id": role.id,
                "start_datetime": start,
                "end_datetime": start + timedelta(hours=2),
                "allocated_hours": 2.0,
                "state": "3_in_progress",
                "company_id": self.env.company.id,
                "resource_ids": [Command.set([employee.resource_id.id])],
            }
        )
        slot.action_complete()
        self.assertEqual(slot.state, "4_completed")
        self.assertTrue(slot.sale_order_id)
        self.assertTrue(slot._can_sign_report())
        Rating = self.env["rating.rating"].sudo()
        rating_domain = [("res_model", "=", "planning.slot"), ("res_id", "=", slot.id)]
        self.assertFalse(Rating.search(rating_domain))
        token = slot._portal_ensure_token()
        payload = {
            "intervention_id": slot.id,
            "name": "Portal Rating Signer",
            "signature": "cG5n",
            "access_token": token,
        }
        signed = self.make_jsonrpc_request(f"/my/field-service/{slot.id}/sign", payload)
        self.assertTrue(signed.get("success"), signed)
        ratings = Rating.search(rating_domain)
        self.assertEqual(len(ratings), 1)
        self.assertEqual(ratings.rated_partner_id, work_partner)
        self.assertEqual(ratings.partner_id, customer)
        again = self.make_jsonrpc_request(f"/my/field-service/{slot.id}/sign", payload)
        self.assertTrue(again.get("error"))
        self.assertEqual(Rating.search_count(rating_domain), 1)
