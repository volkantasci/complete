# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityMrpR1Acceptance(TransactionCase):
    """Wave R1 A20: manufacturing quality generation groups moves by production, scrap excluded."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.mrp_type = cls.warehouse.manu_type_id
        cls.team = cls.env["quality.alert.team"].create({"name": "R1 Factory QA Team"})
        cls.passfail = cls.env.ref("quality.test_type_passfail")
        cls.finished = cls.env["product.product"].create(
            {"name": "R1 Finished Pump", "is_storable": True}
        )
        cls.component = cls.env["product.product"].create(
            {"name": "R1 Component Rotor", "is_storable": True}
        )
        cls.scrap_product = cls.env["product.product"].create(
            {"name": "R1 Scrap Product", "is_storable": True}
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.component.id,
                            "product_qty": 2.0,
                        }
                    )
                ],
            }
        )

    def _point(self, title, product):
        return self.env["quality.point"].create(
            {
                "title": title,
                "apply_to": "products",
                "product_ids": [Command.set([product.id])],
                "picking_type_ids": [Command.set([self.mrp_type.id])],
                "measure_on": "product",
                "measure_frequency_type": "all",
                "test_type_id": self.passfail.id,
                "team_id": self.team.id,
            }
        )

    def _make_mo(self):
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.finished.id,
                "product_qty": 2.0,
                "bom_id": self.bom.id,
                "picking_type_id": self.mrp_type.id,
                "company_id": self.company.id,
            }
        )
        mo.action_confirm()
        return mo

    def test_a20_generation_groups_by_production_and_excludes_scrap(self):
        pt_finished = self._point("R1 Finished Check", self.finished)
        pt_component = self._point("R1 Component Check", self.component)
        pt_scrap = self._point("R1 Scrap Check", self.scrap_product)
        mo = self._make_mo()
        self.assertTrue(mo.move_raw_ids, 'the BoM components must produce raw moves')
        self.assertTrue(mo.move_finished_ids)
        checks = mo.check_ids
        self.assertEqual(set(checks.mapped('production_id').ids), {mo.id})
        finished_checks = checks.filtered(lambda c: c.point_id == pt_finished)
        component_checks = checks.filtered(lambda c: c.point_id == pt_component)
        self.assertEqual(len(finished_checks), 1)
        self.assertEqual(finished_checks.product_id, self.finished)
        self.assertEqual(len(component_checks), 1)
        self.assertEqual(component_checks.product_id, self.component)
        self.assertEqual(component_checks.move_id, mo.move_raw_ids[:1])
        self.assertFalse(checks.filtered(lambda c: c.point_id == pt_scrap))
        before = len(mo.check_ids)

        # A scrap move of the same production, flagged as scrap, never generates checks.
        scrap_loc = self.company.scrap_location_id or self.env["stock.location"].search(
            [("usage", "=", "inventory"), ("company_id", "=", self.company.id)], limit=1
        )
        scrap_move = self.env["stock.move"].create(
            {
                "product_id": self.scrap_product.id,
                "product_uom_qty": 1.0,
                "uom_id": self.scrap_product.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": scrap_loc.id,
                "production_id": mo.id,
                "is_scrap": True,
            }
        )
        scrap_move._create_quality_checks_for_mo()
        self.assertEqual(len(mo.check_ids), before)
        self.assertFalse(mo.check_ids.filtered(lambda c: c.point_id == pt_scrap))

        # A production move whose source is the scrap/inventory location is excluded too.
        inventory_move = self.env["stock.move"].create(
            {
                "product_id": self.scrap_product.id,
                "product_uom_qty": 1.0,
                "uom_id": self.scrap_product.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "production_id": mo.id,
            }
        )
        inventory_move.write(
            {
                "location_id": scrap_loc.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
            }
        )
        inventory_move.flush_recordset(["location_id", "location_dest_id"])
        self.assertEqual(inventory_move.location_id.usage, "inventory")
        inventory_move._create_quality_checks_for_mo()
        self.assertEqual(len(mo.check_ids), before)

        # Re-running the generation on the production moves stays idempotent.
        (mo.move_raw_ids | mo.move_finished_ids)._create_quality_checks_for_mo()
        self.assertEqual(len(mo.check_ids), before)
