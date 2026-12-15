# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceSaleWorksheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Cedar Ridge"})
        cls.role = cls.env["planning.role"].create({"name": "Field Service Technician"})
        cls.template = cls.env["worksheet.template"].create(
            {
                "name": "Cooling Tower Checklist",
                "res_model": "planning.slot",
                "worksheet_properties_definition": [
                    {"name": "ok", "type": "boolean", "string": "Checked"}
                ],
            }
        )
        cls.product = cls.env["product.template"].create(
            {
                "name": "Onsite Maintenance",
                "type": "service",
                "invoice_policy": "delivery",
                "service_type": "timesheet",
                "service_policy": "delivered_timesheet",
                "planning_enabled": True,
                "planning_role_id": cls.role.id,
                "worksheet_template_id": cls.template.id,
            }
        )

    def test_a5_product_default_worksheet_and_shift_propagation(self):
        self.assertEqual(self.product.worksheet_template_id, self.template)
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    Command.create(
                        {"product_id": self.product.product_variant_id.id, "product_uom_qty": 2.0}
                    )
                ],
            }
        )
        order.action_confirm()
        slot = order.order_line.planning_slot_ids[:1]
        self.assertTrue(slot)
        self.assertEqual(slot.worksheet_template_id, self.template)
        self.assertTrue(slot._is_intervention_report_available())
        # Disabling Plan Services clears the worksheet default
        self.product.planning_enabled = False
        self.assertFalse(self.product.worksheet_template_id)
