# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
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
