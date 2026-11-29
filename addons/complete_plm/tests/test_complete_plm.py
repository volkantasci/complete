# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompletePlm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.assembly = cls.env["product.product"].create(
            {"name": "Hydraulic Valve Assembly", "is_storable": True}
        )
        cls.bolt = cls.env["product.product"].create({"name": "M8 Steel Bolt", "is_storable": True})
        cls.gasket = cls.env["product.product"].create({"name": "PTFE Gasket", "is_storable": True})
        cls.spring = cls.env["product.product"].create(
            {"name": "Inconel Spring", "is_storable": True}
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.assembly.product_tmpl_id.id,
                "product_qty": 1.0,
                "code": "VALVE",
                "bom_line_ids": [
                    Command.create({"product_id": cls.bolt.id, "product_qty": 4.0}),
                    Command.create({"product_id": cls.gasket.id, "product_qty": 1.0}),
                ],
            }
        )

    def _new_eco(self, title="Upgrade valve fasteners"):
        return self.env["complete.plm.change"].create(
            {
                "title": title,
                "change_scope": "bom",
                "product_tmpl_id": self.assembly.product_tmpl_id.id,
                "source_bom_id": self.bom.id,
            }
        )

    def test_bom_revision_delta_and_apply_lifecycle(self):
        eco = self._new_eco()
        self.assertTrue(eco.code.startswith("ECO/"))
        self.assertEqual(eco.revision_state, "draft")

        eco.action_start_revision()
        self.assertEqual(eco.revision_state, "in_revision")
        self.assertTrue(eco.draft_bom_id)
        self.assertFalse(eco.draft_bom_id.active)
        self.assertEqual(eco.draft_bom_id.revision_number, 2)
        self.assertFalse(eco.delta_line_ids)

        # Edit staging BoM: update bolt qty 4->6, remove gasket, add spring qty 2
        bolt_line = eco.draft_bom_id.bom_line_ids.filtered(lambda ln: ln.product_id == self.bolt)
        gasket_line = eco.draft_bom_id.bom_line_ids.filtered(
            lambda ln: ln.product_id == self.gasket
        )
        bolt_line.product_qty = 6.0
        gasket_line.unlink()
        eco.draft_bom_id.write(
            {
                "bom_line_ids": [
                    Command.create({"product_id": self.spring.id, "product_qty": 2.0})
                ]
            }
        )

        eco.action_refresh_delta()
        kinds = {d.product_id.id: (d.change_kind, d.delta_qty) for d in eco.delta_line_ids}
        self.assertEqual(kinds[self.bolt.id], ("updated", 2.0))
        self.assertEqual(kinds[self.gasket.id], ("removed", -1.0))
        self.assertEqual(kinds[self.spring.id], ("added", 2.0))

        # Cannot apply before approved stage
        with self.assertRaises(UserError):
            eco.action_apply_revision()

        eco.stage_id = self.env.ref("complete_plm.plm_stage_approved")
        eco.action_apply_revision()
        self.assertEqual(eco.revision_state, "applied")
        self.assertEqual(eco.stage_id, self.env.ref("complete_plm.plm_stage_applied"))
        self.assertTrue(eco.applied_date)
        self.assertTrue(eco.draft_bom_id.active)
        self.assertFalse(self.bom.active)
        self.assertEqual(self.bom.plm_change_count, 1)

    def test_reject_revision_keeps_source_active(self):
        eco = self._new_eco("Experimental gasket swap")
        eco.action_start_revision()
        eco.action_reject_revision()
        self.assertEqual(eco.revision_state, "rejected")
        self.assertEqual(eco.stage_id, self.env.ref("complete_plm.plm_stage_rejected"))
        self.assertTrue(self.bom.active)
        self.assertFalse(eco.draft_bom_id.active)
        with self.assertRaises(UserError):
            eco.action_apply_revision()
