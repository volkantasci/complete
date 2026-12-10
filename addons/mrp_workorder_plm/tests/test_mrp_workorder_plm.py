# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@tagged("post_install", "-at_install")
class TestMrpWorkorderPlmBridge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["quality.alert.team"].create({"name": "PLM QA Team"})
        cls.tt_inst = cls.env.ref("quality.test_type_instructions")
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.wc = cls.env["mrp.workcenter"].create({"name": "Enclosure Bench"})
        cls.product = cls.env["product.product"].create(
            {"name": "Control Box", "is_storable": True}
        )
        cls.bom = cls.env["mrp.bom"].create(
            {"product_tmpl_id": cls.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        cls.op = cls.env["mrp.routing.workcenter"].create(
            {"name": "Mount Harness", "bom_id": cls.bom.id, "workcenter_id": cls.wc.id}
        )
        cls.pt_keep = cls.env["quality.point"].create(
            {
                "title": "Route Wiring",
                "sequence": 10,
                "operation_id": cls.op.id,
                "team_id": cls.team.id,
                "test_type_id": cls.tt_inst.id,
                "note": "<p>Clip along left rail.</p>",
            }
        )
        cls.pt_drop = cls.env["quality.point"].create(
            {
                "title": "Legacy Sticker",
                "sequence": 20,
                "operation_id": cls.op.id,
                "team_id": cls.team.id,
                "test_type_id": cls.tt_inst.id,
                "note": "<p>Apply old label.</p>",
            }
        )

    def test_a9_eco_routing_instruction_diffs_and_report(self):
        eco = self.env["mrp.eco"].create(
            {
                "name": "ECO Harness Rev 2",
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "bom_id": self.bom.id,
            }
        )
        eco.action_new_revision()
        draft_op = eco.new_bom_id.operation_ids[:1]
        by_title = {p.title: p for p in draft_op.quality_point_ids}
        by_title["Route Wiring"].test_type_id = self.tt_pf
        by_title["Legacy Sticker"].unlink()
        self.env["quality.point"].create(
            {
                "title": "Continuity Test",
                "sequence": 30,
                "operation_id": draft_op.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        eco.invalidate_recordset(["routing_change_ids"])
        descs = "\n".join(filter(None, eco.routing_change_ids.mapped("description")))
        self.assertIn("Update: Route Wiring", descs)
        self.assertIn("Delete: Legacy Sticker", descs)
        self.assertIn("Add: Continuity Test", descs)

        report_vals = self.env["report.mrp_plm.eco_changes"]._get_report_values(eco.ids)
        self.assertTrue(report_vals["display_description"])

    def test_a9_shop_floor_proposals_and_revision_bom_clone(self):
        mo = self.env["mrp.production"].create(
            {"product_id": self.product.id, "product_qty": 1.0, "bom_id": self.bom.id}
        )
        mo.action_confirm()
        wo = mo.workorder_ids[:1]

        # Add step splices into chain and creates open ECO draft suggestion
        extra = self.env["quality.check"].create(
            {
                "workorder_id": wo.id,
                "title": "Ground Strap Check",
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        extra.add_check_in_chain()
        eco = self.env["mrp.eco"].search([("bom_id", "=", self.bom.id)], limit=1)
        self.assertTrue(eco and eco.new_bom_id)
        self.assertIn("New Step Suggestion: Ground Strap Check", extra.point_id.title)

        # Update step & attach picture on draft point
        keep_chk = wo.check_ids.filtered(lambda c: c.title == "Route Wiring")[:1]
        self.env["propose.change"].create(
            {
                "workorder_id": wo.id,
                "step_id": keep_chk.id,
                "change_type": "set_picture",
                "picture": base64.b64encode(TINY_PNG).decode("ascii"),
                "comment": "Clearer routing angle",
            }
        ).process()
        draft_keep = eco.new_bom_id.operation_ids.quality_point_ids.filtered(
            lambda p: p.title == "Route Wiring"
        )[:1]
        self.assertIn("/web/image/", str(draft_keep.note or ""))

        # Missing step creates To-Do activity on ECO
        orphan = self.env["quality.check"].create(
            {
                "workorder_id": wo.id,
                "title": "Ad-hoc Unlinked",
                "team_id": self.team.id,
                "test_type_id": self.tt_inst.id,
            }
        )
        before_acts = len(eco.activity_ids)
        self.env["propose.change"].create(
            {
                "workorder_id": wo.id,
                "step_id": orphan.id,
                "change_type": "update_step",
                "title": "Ad-hoc Updated",
                "comment": "Please review",
            }
        ).process()
        self.assertEqual(len(eco.activity_ids), before_acts + 1)

        # Remove step deletes matching draft point
        drop_chk = wo.check_ids.filtered(lambda c: c.title == "Legacy Sticker")[:1]
        self.env["propose.change"].create(
            {
                "workorder_id": wo.id,
                "step_id": drop_chk.id,
                "change_type": "remove_step",
                "comment": "Obsolete decal",
            }
        ).process()
        self.assertFalse(
            eco.new_bom_id.operation_ids.quality_point_ids.filtered(
                lambda p: p.title == "Legacy Sticker"
            )
        )

        # Ambiguous operation in draft BoM raises UserError
        self.env["mrp.routing.workcenter"].create(
            {"name": "Mount Harness", "bom_id": eco.new_bom_id.id, "workcenter_id": self.wc.id}
        )
        dup_chk = self.env["quality.check"].create(
            {
                "workorder_id": wo.id,
                "title": "Should Fail Ambiguous",
                "team_id": self.team.id,
                "test_type_id": self.tt_inst.id,
            }
        )
        with self.assertRaises(UserError):
            dup_chk.add_check_in_chain()

        # MO _create_revision_bom clones baseline operation steps
        rev_bom = mo._create_revision_bom()
        rev_titles = set(rev_bom.operation_ids.mapped("quality_point_ids.title"))
        self.assertEqual(rev_titles, {"Route Wiring", "Legacy Sticker"})
