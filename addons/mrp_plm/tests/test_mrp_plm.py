# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


def _sample_pdf_bytes(marker):
    """Build a minimal valid PDF 1.4 payload carrying a distinct text marker."""
    stream = f"BT /F1 10 Tf 36 720 Td ({marker}) Tj ET".encode("ascii")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj\n"
        ),
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    buf.extend(trailer.encode("ascii"))
    return bytes(buf)


@tagged("post_install", "-at_install")
class TestMrpPlmWorkflows(TransactionCase):
    """End-to-end backend tests covering PLM acceptance scenarios A1 through A12."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.uom_dozen = cls.env.ref("uom.product_uom_dozen")
        cls.uom_kg = cls.env.ref("uom.product_uom_kgm")

        grp_user = cls.env.ref("base.group_user")
        grp_mrp_mgr = cls.env.ref("mrp.group_mrp_manager")
        grp_plm_user = cls.env.ref("mrp_plm.group_plm_user")
        grp_plm_mgr = cls.env.ref("mrp_plm.group_plm_manager")

        cls.plm_mgr = cls.env["res.users"].create(
            {
                "name": "Plm Admin Tester",
                "login": "plm_admin_tester",
                "email": "plm_admin_tester@test.example",
                "group_ids": [Command.set([grp_user.id, grp_plm_mgr.id])],
            }
        )
        cls.plm_user_a = cls.env["res.users"].create(
            {
                "name": "Reviewer Alpha",
                "login": "plm_reviewer_a",
                "email": "plm_reviewer_a@test.example",
                "group_ids": [Command.set([grp_user.id, grp_plm_user.id])],
            }
        )
        cls.plm_user_b = cls.env["res.users"].create(
            {
                "name": "Reviewer Beta",
                "login": "plm_reviewer_b",
                "email": "plm_reviewer_b@test.example",
                "group_ids": [Command.set([grp_user.id, grp_plm_user.id])],
            }
        )
        cls.plm_user_c = cls.env["res.users"].create(
            {
                "name": "Reviewer Gamma",
                "login": "plm_reviewer_c",
                "email": "plm_reviewer_c@test.example",
                "group_ids": [Command.set([grp_user.id, grp_plm_user.id])],
            }
        )
        cls.mrp_only_mgr = cls.env["res.users"].create(
            {
                "name": "Shopfloor Manager Only",
                "login": "mrp_only_mgr_plm",
                "email": "mrp_only_mgr_plm@test.example",
                "group_ids": [Command.set([grp_user.id, grp_mrp_mgr.id])],
            }
        )

        # Fresh isolated ECO type & stages so demo templates never interfere
        cls.eco_type = cls.env["mrp.eco.type"].create({"name": "Test Engineering Type"})
        cls.stage_new = cls.env["mrp.eco.stage"].create(
            {
                "name": "T-New",
                "sequence": 1,
                "type_ids": [Command.set([cls.eco_type.id])],
            }
        )
        cls.stage_prog = cls.env["mrp.eco.stage"].create(
            {
                "name": "T-Progress",
                "sequence": 2,
                "type_ids": [Command.set([cls.eco_type.id])],
            }
        )
        cls.stage_valid = cls.env["mrp.eco.stage"].create(
            {
                "name": "T-Validated",
                "sequence": 3,
                "allow_apply_change": True,
                "type_ids": [Command.set([cls.eco_type.id])],
            }
        )
        cls.stage_done = cls.env["mrp.eco.stage"].create(
            {
                "name": "T-Effective",
                "sequence": 4,
                "folded": True,
                "allow_apply_change": True,
                "final_stage": True,
                "type_ids": [Command.set([cls.eco_type.id])],
            }
        )

        cls.wc_a = cls.env["mrp.workcenter"].create(
            {"name": "Mill A", "costs_hour": 60.0}
        )
        cls.wc_b = cls.env["mrp.workcenter"].create(
            {"name": "Laser B", "costs_hour": 120.0}
        )

        cls.comp_frame = cls.env["product.product"].create(
            {"name": "Frame Plate X", "is_storable": True, "standard_price": 45.0}
        )
        cls.comp_bolt = cls.env["product.product"].create(
            {"name": "Bolt M4 X", "is_storable": True, "standard_price": 1.5}
        )
        cls.comp_spacer = cls.env["product.product"].create(
            {"name": "Spacer X", "is_storable": True, "standard_price": 0.8}
        )
        cls.comp_mount = cls.env["product.product"].create(
            {"name": "Mount X", "is_storable": True, "standard_price": 18.0}
        )
        cls.byp_scrap = cls.env["product.product"].create(
            {
                "name": "Scrap X",
                "is_storable": True,
                "uom_id": cls.uom_kg.id,
                "standard_price": 2.0,
            }
        )
        cls.byp_dust = cls.env["product.product"].create(
            {
                "name": "Dust X",
                "is_storable": True,
                "uom_id": cls.uom_kg.id,
                "standard_price": 1.0,
            }
        )
        cls.sub_tmpl = cls.env["product.template"].create(
            {"name": "Sub Assembly Unit", "is_storable": True}
        )
        cls.parent_tmpl = cls.env["product.template"].create(
            {"name": "Top Level Kit", "is_storable": True}
        )

    def _make_base_bom(self, tmpl=None):
        target = tmpl or self.sub_tmpl
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": target.id,
                "product_qty": 1.0,
                "code": "BOM-TST",
            }
        )
        op_mill = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Milling",
                "bom_id": bom.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 30.0,
            }
        )
        op_fast = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Fastening",
                "bom_id": bom.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 20.0,
            }
        )
        self.env["mrp.bom.line"].create(
            [
                {
                    "bom_id": bom.id,
                    "product_id": self.comp_frame.id,
                    "product_qty": 2.0,
                    "operation_id": op_mill.id,
                },
                {
                    "bom_id": bom.id,
                    "product_id": self.comp_bolt.id,
                    "product_qty": 12.0,
                    "uom_id": self.uom_unit.id,
                    "operation_id": op_fast.id,
                },
                {
                    "bom_id": bom.id,
                    "product_id": self.comp_spacer.id,
                    "product_qty": 8.0,
                },
            ]
        )
        self.env["mrp.bom.byproduct"].create(
            {
                "bom_id": bom.id,
                "product_id": self.byp_scrap.id,
                "product_qty": 1.0,
                "uom_id": self.uom_kg.id,
            }
        )
        return bom

    def test_a01_sequence_naming_counters_and_missing_product_guard(self):
        bom = self._make_base_bom()
        eco = self.env["mrp.eco"].with_user(self.plm_user_a).create(
            {
                "name": "Initial Frame Update",
                "type_id": self.eco_type.id,
                "product_tmpl_id": self.sub_tmpl.id,
                "bom_id": bom.id,
            }
        )
        self.assertRegex(eco.name, r"^ECO\d{4}: Initial Frame Update$")
        self.assertEqual(eco.state, "confirmed")
        self.assertEqual(eco.stage_id, self.stage_new)
        self.assertGreaterEqual(self.sub_tmpl.eco_count, 1)
        self.assertGreaterEqual(bom.eco_count, 1)

        # Writing blank name must be ignored
        original_name = eco.name
        eco.write({"name": "   "})
        self.assertEqual(eco.name, original_name)

        # Blank title gets sequence prefix only & missing product blocks revision start
        eco_empty = self.env["mrp.eco"].create({"name": "", "type_id": self.eco_type.id})
        self.assertRegex(eco_empty.name, r"^ECO\d{4}$")
        with self.assertRaises(UserError):
            eco_empty.action_new_revision()

    def test_a02_start_revision_clones_bom_and_template_variant_documents(self):
        bom = self._make_base_bom()
        doc_tmpl = self.env["product.document"].create(
            {
                "name": "Template_Spec.pdf",
                "res_model": "product.template",
                "res_id": self.sub_tmpl.id,
                "raw": _sample_pdf_bytes("template"),
                "mimetype": "application/pdf",
            }
        )
        doc_var = self.env["product.document"].create(
            {
                "name": "Variant_Sheet.pdf",
                "res_model": "product.product",
                "res_id": self.sub_tmpl.product_variant_id.id,
                "raw": _sample_pdf_bytes("variant"),
                "mimetype": "application/pdf",
            }
        )
        eco = self.env["mrp.eco"].create(
            {
                "name": "Clone Check",
                "type_id": self.eco_type.id,
                "product_tmpl_id": self.sub_tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()
        self.assertEqual(eco.state, "progress")
        self.assertTrue(eco.new_bom_id)
        self.assertFalse(eco.new_bom_id.active)
        self.assertEqual(eco.new_bom_id.version, bom.version)
        self.assertEqual(eco.new_bom_id.previous_bom_id, bom)
        self.assertTrue(bom.active)
        self.assertEqual(eco.document_count, 2)

        eco_docs = self.env["product.document"].search(
            [("res_model", "=", "mrp.eco"), ("res_id", "=", eco.id)]
        )
        origins = set(eco_docs.mapped("origin_attachment_id").ids)
        self.assertEqual(origins, {doc_tmpl.ir_attachment_id.id, doc_var.ir_attachment_id.id})

    def test_a03_diffs_costs_duplicates_and_high_precision(self):
        bom = self._make_base_bom()
        eco = self.env["mrp.eco"].create(
            {
                "name": "Full Diff Matrix",
                "type_id": self.eco_type.id,
                "product_tmpl_id": self.sub_tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()
        rev = eco.new_bom_id

        # Update frame qty 2->3 and clear op
        frame_ln = rev.bom_line_ids.filtered(lambda ln: ln.product_id == self.comp_frame)
        frame_ln.write({"product_qty": 3.0, "operation_id": False})
        # Update bolt 12 Units -> 2 Dozens (24 Units -> +12 * 1.5 = +18.00)
        bolt_ln = rev.bom_line_ids.filtered(lambda ln: ln.product_id == self.comp_bolt)
        bolt_ln.write({"product_qty": 2.0, "uom_id": self.uom_dozen.id, "operation_id": False})
        # Remove spacer (-8 * 0.8 = -6.40)
        rev.bom_line_ids.filtered(lambda ln: ln.product_id == self.comp_spacer).unlink()
        # Add mount (+4 * 18 = +72.00)
        self.env["mrp.bom.line"].create(
            {"bom_id": rev.id, "product_id": self.comp_mount.id, "product_qty": 4.0}
        )
        # Update & add by-products (excluded from total_cost)
        rev.byproduct_ids.filtered(lambda b: b.product_id == self.byp_scrap).write(
            {"product_qty": 1.5}
        )
        self.env["mrp.bom.byproduct"].create(
            {
                "bom_id": rev.id,
                "product_id": self.byp_dust.id,
                "product_qty": 0.5,
                "uom_id": self.uom_kg.id,
            }
        )
        # Routing: Milling A(30m=$30)->B(20m=$40,+10), drop Fastening(-20), add QA(15m,+15)
        op_mill = rev.operation_ids.filtered(lambda o: o.name == "Milling")
        op_mill.write({"workcenter_id": self.wc_b.id, "time_cycle_manual": 20.0})
        rev.operation_ids.filtered(lambda o: o.name == "Fastening").unlink()
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "QA Check",
                "bom_id": rev.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 15.0,
            }
        )

        self.assertEqual(len(eco.bom_change_ids_on_line), 4)
        self.assertEqual(len(eco.bom_change_ids_on_byproduct), 2)
        self.assertEqual(len(eco.routing_change_ids), 3)

        by_prod = {ch.product_id: ch for ch in eco.bom_change_ids_on_line}
        self.assertAlmostEqual(by_prod[self.comp_frame].cost_computed, 45.0, places=2)
        self.assertAlmostEqual(by_prod[self.comp_bolt].upd_product_qty, -10.0, places=2)
        self.assertAlmostEqual(by_prod[self.comp_bolt].cost_computed, 18.0, places=2)
        self.assertIn("Unit:", by_prod[self.comp_bolt].description)
        self.assertIn("Consumed in Operation:", by_prod[self.comp_frame].description)
        self.assertAlmostEqual(by_prod[self.comp_mount].cost_computed, 72.0, places=2)
        self.assertAlmostEqual(by_prod[self.comp_spacer].cost_computed, -6.4, places=2)

        # Component sum: 45 + 18 + 72 - 6.4 = 128.60; Routing sum: +10 - 20 + 15 = +5.00 => 133.60
        self.assertAlmostEqual(eco.total_cost, 133.6, places=2)

        # Duplicate component lines paired FIFO without collapsing
        dup_tmpl = self.env["product.template"].create({"name": "Dup Line Product"})
        dup_bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": dup_tmpl.id,
                "bom_line_ids": [
                    Command.create({"product_id": self.comp_bolt.id, "product_qty": 2.0}),
                    Command.create({"product_id": self.comp_bolt.id, "product_qty": 5.0}),
                ],
            }
        )
        eco_dup = self.env["mrp.eco"].create(
            {
                "name": "FIFO Pairing",
                "type_id": self.eco_type.id,
                "product_tmpl_id": dup_tmpl.id,
                "bom_id": dup_bom.id,
            }
        )
        eco_dup.action_new_revision()
        eco_dup.new_bom_id.bom_line_ids[0].product_qty = 4.0
        self.assertEqual(len(eco_dup.bom_change_ids_on_line), 1)
        self.assertAlmostEqual(eco_dup.bom_change_ids_on_line.upd_product_qty, 2.0, places=4)

        # High-precision UoM delta
        dp = self.env.ref("uom.decimal_product_uom")
        dp.digits = 4
        fine_uom = self.env["uom.uom"].create(
            {
                "name": "MicroGramUnit",
                "relative_factor": 1.0,
                "relative_uom_id": self.uom_unit.id,
            }
        )
        fine_bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": dup_tmpl.id,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": self.comp_spacer.id,
                            "product_qty": 1.0000,
                            "uom_id": fine_uom.id,
                        }
                    )
                ],
            }
        )
        eco_fine = self.env["mrp.eco"].create(
            {
                "name": "Fine Precision",
                "type_id": self.eco_type.id,
                "product_tmpl_id": dup_tmpl.id,
                "bom_id": fine_bom.id,
            }
        )
        eco_fine.action_new_revision()
        eco_fine.new_bom_id.bom_line_ids[0].product_qty = 1.0003
        self.assertEqual(len(eco_fine.bom_change_ids_on_line), 1)
        self.assertAlmostEqual(eco_fine.bom_change_ids_on_line.upd_product_qty, 0.0003, places=4)

    def test_a04_multi_role_stage_approvals_and_guards(self):
        tpl_model = self.env["mrp.eco.approval.template"]
        tpl_model.create(
            [
                {
                    "name": "Role A Mandatory",
                    "approval_type": "mandatory",
                    "stage_id": self.stage_prog.id,
                    "user_ids": [Command.set([self.plm_user_a.id])],
                },
                {
                    "name": "Role B Optional",
                    "approval_type": "optional",
                    "stage_id": self.stage_prog.id,
                    "user_ids": [Command.set([self.plm_user_b.id])],
                },
                {
                    "name": "Role C Comment",
                    "approval_type": "comment",
                    "stage_id": self.stage_prog.id,
                    "user_ids": [Command.set([self.plm_user_c.id])],
                },
            ]
        )
        self.assertTrue(self.stage_prog.is_blocking)

        # Duplicate user on same stage must fail
        with self.assertRaises(ValidationError):
            tpl_model.create(
                {
                    "name": "Duplicate Role",
                    "approval_type": "optional",
                    "stage_id": self.stage_prog.id,
                    "user_ids": [Command.set([self.plm_user_a.id])],
                }
            )

        eco = self.env["mrp.eco"].create(
            {
                "name": "Approval Gate Test",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_new.id,
                "product_tmpl_id": self.sub_tmpl.id,
            }
        )

        # Cannot skip over blocking intermediate stage
        with self.assertRaises(UserError):
            eco.write({"stage_id": self.stage_valid.id})

        # Enter progress stage -> creates 3 open approval rows + 3 activities
        eco.write({"stage_id": self.stage_prog.id})
        self.assertEqual(len(eco.approval_ids.filtered(lambda a: not a.is_closed)), 3)
        self.assertEqual(len(eco.activity_ids), 3)
        self.assertEqual(eco.kanban_state, "normal")

        # Forward advance blocked while mandatory pending
        with self.assertRaises(UserError):
            eco.write({"stage_id": self.stage_valid.id})

        # Comment-only user posts comment -> auto-marked commented
        eco.with_user(self.plm_user_c).message_post(
            body="Looks good from QA perspective.",
            subtype_xmlid="mail.mt_comment",
        )
        c_row = eco.approval_ids.filtered(lambda a: a.name == "Role C Comment")
        self.assertEqual(c_row.status, "comment")
        self.assertEqual(c_row.user_id, self.plm_user_c)

        # Role A rejects -> Blocked, still cannot advance
        eco.with_user(self.plm_user_a).reject()
        self.assertEqual(eco.kanban_state, "blocked")
        self.assertFalse(eco.with_user(self.plm_user_a).user_can_reject)
        self.assertTrue(eco.with_user(self.plm_user_a).user_can_approve)
        with self.assertRaises(UserError):
            eco.write({"stage_id": self.stage_valid.id})

        # Backward move is ALWAYS allowed even while blocked
        eco.write({"stage_id": self.stage_new.id})
        self.assertEqual(eco.stage_id, self.stage_new)

        # Re-enter progress, Role A approves -> Ready, unlocks advance
        eco.write({"stage_id": self.stage_prog.id})
        eco.with_user(self.plm_user_a).approve()
        self.assertEqual(eco.kanban_state, "done")
        eco.write({"stage_id": self.stage_valid.id})
        self.assertEqual(eco.stage_id, self.stage_valid)

    def test_a05_live_baseline_rebase_by_non_plm_user_and_revert(self):
        bom = self._make_base_bom()
        eco = self.env["mrp.eco"].create(
            {
                "name": "Live Rebase Test",
                "type_id": self.eco_type.id,
                "product_tmpl_id": self.sub_tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()

        # Non-PLM Manufacturing Manager edits live baseline BoM
        frame_ln = bom.bom_line_ids.filtered(lambda ln: ln.product_id == self.comp_frame)
        frame_ln.with_user(self.mrp_only_mgr).write({"product_qty": 5.0})
        self.assertEqual(eco.state, "rebase")
        self.assertEqual(len(eco.bom_rebase_ids), 1)
        self.assertAlmostEqual(eco.bom_rebase_ids.upd_product_qty, 3.0)

        # Revert live edit back to original -> rebase clears & returns to progress
        frame_ln.with_user(self.mrp_only_mgr).write({"product_qty": 2.0})
        self.assertFalse(eco.bom_rebase_ids)
        self.assertEqual(eco.state, "progress")

        # Non-conflicting add, update, and remove merged on apply_rebase
        frame_ln.with_user(self.mrp_only_mgr).write({"product_qty": 4.0})
        bom.bom_line_ids.filtered(lambda ln: ln.product_id == self.comp_spacer).with_user(
            self.mrp_only_mgr
        ).unlink()
        self.env["mrp.bom.line"].with_user(self.mrp_only_mgr).create(
            {"bom_id": bom.id, "product_id": self.comp_mount.id, "product_qty": 3.0}
        )
        self.assertEqual(eco.state, "rebase")
        eco.apply_rebase()
        self.assertEqual(eco.state, "progress")
        self.assertFalse(eco.bom_rebase_ids)
        rev_qtys = {ln.product_id: ln.product_qty for ln in eco.new_bom_id.bom_line_ids}
        self.assertAlmostEqual(rev_qtys[self.comp_frame], 4.0)
        self.assertAlmostEqual(rev_qtys[self.comp_mount], 3.0)
        self.assertNotIn(self.comp_spacer, rev_qtys)

    def test_a06_concurrent_ecos_rebase_and_conflict_resolution(self):
        bom_v1 = self._make_base_bom()
        eco1, eco2, eco3 = self.env["mrp.eco"].create(
            [
                {
                    "name": "Concurrent 1",
                    "type_id": self.eco_type.id,
                    "stage_id": self.stage_valid.id,
                    "product_tmpl_id": self.sub_tmpl.id,
                    "bom_id": bom_v1.id,
                },
                {
                    "name": "Concurrent 2",
                    "type_id": self.eco_type.id,
                    "product_tmpl_id": self.sub_tmpl.id,
                    "bom_id": bom_v1.id,
                },
                {
                    "name": "Concurrent 3",
                    "type_id": self.eco_type.id,
                    "product_tmpl_id": self.sub_tmpl.id,
                    "bom_id": bom_v1.id,
                },
            ]
        )
        (eco1 | eco2 | eco3).action_new_revision()

        # ECO 1 changes Frame 2 -> 4 and applies via Update Versions wizard (v1 -> v2)
        eco1.new_bom_id.bom_line_ids.filtered(
            lambda ln: ln.product_id == self.comp_frame
        ).product_qty = 4.0
        # ECO 3 ALSO modifies Frame 2 -> 9 (will conflict!)
        eco3.new_bom_id.bom_line_ids.filtered(
            lambda ln: ln.product_id == self.comp_frame
        ).product_qty = 9.0

        wiz_action = eco1.open_wizard()
        wiz = self.env["mrp.eco.update.product.version"].browse(wiz_action["res_id"])
        wiz.action_apply()

        bom_v2 = eco1.new_bom_id
        self.assertFalse(bom_v1.active)
        self.assertTrue(bom_v2.active)
        self.assertEqual(bom_v2.version, 2)
        self.assertEqual(eco1.state, "done")
        self.assertEqual(eco1.stage_id, self.stage_done)

        # Siblings moved to rebase with previous_change_ids populated
        self.assertEqual(eco2.state, "rebase")
        self.assertEqual(eco3.state, "rebase")
        self.assertEqual(len(eco2.previous_change_ids), 1)
        self.assertEqual(len(eco3.previous_change_ids), 1)

        # ECO 2 merges cleanly
        eco2.apply_rebase()
        self.assertEqual(eco2.state, "progress")
        self.assertEqual(eco2.bom_id, bom_v2)
        self.assertAlmostEqual(
            eco2.new_bom_id.bom_line_ids.filtered(
                lambda ln: ln.product_id == self.comp_frame
            ).product_qty,
            4.0,
        )

        # ECO 3 detects conflict -> Conflict Resolved keeps its edit (9.0)
        eco3.apply_rebase()
        self.assertEqual(eco3.state, "conflict")
        self.assertTrue(any(eco3.previous_change_ids.mapped("conflict")))
        eco3.conflict_resolve()
        self.assertEqual(eco3.state, "progress")
        self.assertEqual(eco3.bom_id, bom_v2)
        self.assertAlmostEqual(
            eco3.new_bom_id.bom_line_ids.filtered(
                lambda ln: ln.product_id == self.comp_frame
            ).product_qty,
            9.0,
        )

    def test_a07_update_versions_wizard_cascading_and_cost_snapshot(self):
        bom = self._make_base_bom()
        parent_bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": self.parent_tmpl.id,
                "bom_line_ids": [
                    Command.create(
                        {"product_id": self.sub_tmpl.product_variant_id.id, "product_qty": 1.0}
                    )
                ],
            }
        )
        eco = self.env["mrp.eco"].create(
            {
                "name": "Cascade Version Bump",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_valid.id,
                "product_tmpl_id": self.sub_tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()
        eco.new_bom_id.bom_line_ids.filtered(
            lambda ln: ln.product_id == self.comp_frame
        ).product_qty = 3.0
        self.assertEqual(eco.used_in_count, 1)

        # Open & discard -> nothing changes
        eco.open_wizard()
        self.assertEqual(eco.state, "progress")
        self.assertEqual(self.sub_tmpl.version, 1)
        self.assertEqual(self.parent_tmpl.version, 1)

        # Re-open, check all 4 scopes, apply
        wiz_act = eco.open_wizard()
        wiz = self.env["mrp.eco.update.product.version"].browse(wiz_act["res_id"])
        wiz.write(
            {
                "update_product_version": True,
                "update_bom_version": True,
                "update_used_in_product_versions": True,
                "update_used_in_bom_versions": True,
            }
        )
        wiz.action_apply()

        self.assertEqual(eco.state, "done")
        self.assertEqual(eco.stage_id, self.stage_done)
        self.assertEqual(self.sub_tmpl.version, 2)
        self.assertEqual(eco.new_bom_id.version, 2)
        self.assertEqual(self.parent_tmpl.version, 2)
        self.assertEqual(parent_bom.version, 2)

        # Frozen cost must NOT fluctuate when product standard_price changes later
        frozen_total = eco.total_cost
        self.assertAlmostEqual(frozen_total, 45.0, places=2)
        self.comp_frame.standard_price = 999.0
        eco.invalidate_recordset()
        self.assertAlmostEqual(eco.total_cost, 45.0, places=2)

        # Re-applying Done ECO is a safe no-op
        eco.action_apply()
        self.assertEqual(self.sub_tmpl.version, 2)
        self.assertEqual(eco.new_bom_id.version, 2)

    def test_a08_bulk_list_apply_skips_wizard_and_returns_ineligible(self):
        tmpl_a = self.env["product.template"].create({"name": "Bulk A"})
        tmpl_b = self.env["product.template"].create({"name": "Bulk B"})
        bom_a = self._make_base_bom(tmpl_a)
        bom_b = self._make_base_bom(tmpl_b)

        eco_ready = self.env["mrp.eco"].create(
            {
                "name": "Bulk Ready",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_valid.id,
                "product_tmpl_id": tmpl_a.id,
                "bom_id": bom_a.id,
            }
        )
        eco_not_ready = self.env["mrp.eco"].create(
            {
                "name": "Bulk Not Ready",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_new.id,
                "product_tmpl_id": tmpl_b.id,
                "bom_id": bom_b.id,
            }
        )
        (eco_ready | eco_not_ready).action_new_revision()

        result = (eco_ready | eco_not_ready).action_apply()
        self.assertEqual(eco_ready.state, "done")
        # Direct bulk apply preserves version numbers
        self.assertEqual(tmpl_a.version, 1)
        self.assertEqual(eco_ready.new_bom_id.version, 1)

        # Returns filtered action pointing only to ineligible ECO
        self.assertIsInstance(result, dict)
        self.assertEqual(result["res_model"], "mrp.eco")
        self.assertEqual(result["res_id"], eco_not_ready.id)

    def test_a09_product_only_eco_document_sync(self):
        tmpl = self.env["product.template"].create({"name": "Doc Sync Item"})
        orig_del = self.env["product.document"].create(
            {
                "name": "Obsolete.pdf",
                "res_model": "product.template",
                "res_id": tmpl.id,
                "raw": _sample_pdf_bytes("delete-me"),
                "mimetype": "application/pdf",
            }
        )
        orig_ren = self.env["product.document"].create(
            {
                "name": "Manual_Old.pdf",
                "res_model": "product.template",
                "res_id": tmpl.id,
                "raw": _sample_pdf_bytes("keep-binary"),
                "mimetype": "application/pdf",
            }
        )
        eco = self.env["mrp.eco"].create(
            {
                "name": "Doc Only Revision",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_valid.id,
                "product_tmpl_id": tmpl.id,
            }
        )
        eco.action_new_revision()
        self.assertFalse(eco.new_bom_id)

        eco_docs = self.env["product.document"].search(
            [("res_model", "=", "mrp.eco"), ("res_id", "=", eco.id)]
        )
        copy_del = eco_docs.filtered(lambda d: d.origin_attachment_id == orig_del.ir_attachment_id)
        copy_ren = eco_docs.filtered(lambda d: d.origin_attachment_id == orig_ren.ir_attachment_id)

        copy_del.action_archive()
        copy_ren.write({"name": "Manual_Renamed.pdf"})
        new_doc = self.env["product.document"].create(
            {
                "name": "Datasheet_New.pdf",
                "res_model": "mrp.eco",
                "res_id": eco.id,
                "raw": _sample_pdf_bytes("brand-new"),
                "mimetype": "application/pdf",
            }
        )

        eco.action_apply()
        self.assertFalse(orig_del.exists())
        self.assertTrue(orig_ren.exists())
        self.assertEqual(orig_ren.name, "Manual_Renamed.pdf")

        published = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "=", tmpl.id),
                ("name", "=", "Datasheet_New.pdf"),
            ]
        )
        self.assertEqual(len(published), 1)
        self.assertEqual(published.origin_attachment_id, new_doc.ir_attachment_id)
        self.assertFalse(new_doc.origin_attachment_id)

    def test_a10_cross_product_bom_reuse_and_version_graph(self):
        src_tmpl = self.env["product.template"].create({"name": "Gen-1 Chassis"})
        dst_tmpl = self.env["product.template"].create({"name": "Gen-2 Chassis"})
        src_bom = self._make_base_bom(src_tmpl)

        eco = self.env["mrp.eco"].create(
            {
                "name": "Fork Gen-2 BoM",
                "type_id": self.eco_type.id,
                "stage_id": self.stage_valid.id,
                "product_tmpl_id": dst_tmpl.id,
                "bom_id": src_bom.id,
            }
        )
        eco.action_new_revision()
        eco.action_apply()

        self.assertTrue(src_bom.active, "Cross-product source BoM must remain active")
        self.assertTrue(eco.new_bom_id.active)
        self.assertEqual(eco.new_bom_id.product_tmpl_id, dst_tmpl)
        self.assertEqual(eco.new_bom_id.previous_bom_id, src_bom)
        self.assertEqual(src_tmpl.version_count, 2)
        self.assertEqual(dst_tmpl.version_count, 2)

    def test_a11_manufacturing_order_create_eco_and_update_bom(self):
        tmpl = self.env["product.template"].create({"name": "MO Linked Item", "is_storable": True})
        bom_v1 = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": tmpl.id,
                "product_qty": 1.0,
                "uom_id": self.uom_unit.id,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": self.comp_bolt.id,
                            "product_qty": 2.0,
                            "uom_id": self.uom_unit.id,
                        }
                    )
                ],
            }
        )
        # MO without BoM raises UserError on Create ECO
        mo_nobom = self.env["mrp.production"].create(
            {"product_id": tmpl.product_variant_id.id, "product_qty": 1.0}
        )
        mo_nobom.bom_id = False
        with self.assertRaises(UserError):
            mo_nobom.action_create_eco()

        # Confirmed MO for 1 Dozen (12 Units): raise raw bolts 24 -> 36 (3 per unit)
        mo = self.env["mrp.production"].create(
            {
                "product_id": tmpl.product_variant_id.id,
                "bom_id": bom_v1.id,
                "product_qty": 1.0,
                "uom_id": self.uom_dozen.id,
            }
        )
        mo.action_confirm()
        mo.move_raw_ids[0].product_uom_qty = 36.0

        act = mo.action_create_eco()
        ctx = act["context"]
        eco = self.env["mrp.eco"].with_context(**ctx).create(
            {"name": "Scaled From MO", "stage_id": self.stage_valid.id, "type_id": self.eco_type.id}
        )
        self.assertEqual(eco.production_id, mo)
        self.assertEqual(mo.eco_count, 1)

        eco.action_new_revision()
        self.assertAlmostEqual(eco.new_bom_id.bom_line_ids[0].product_qty, 3.0, places=2)

        # Apply revision -> MO computes latest_bom_id and action_update_bom re-links
        eco.action_apply()
        bom_v2 = eco.new_bom_id
        mo.invalidate_recordset()
        self.assertEqual(mo.latest_bom_id, bom_v2)
        mo.action_update_bom()
        self.assertEqual(mo.bom_id, bom_v2)

    def test_a12_email_alias_rbac_and_multicompany_isolation(self):
        alias_domain = self.env["mail.alias.domain"].create({"name": "plm-unit.example"})
        self.eco_type.write({"alias_name": "eco-unit", "alias_domain_id": alias_domain.id})

        raw_email = (
            b"From: engineer@plm-unit.example\r\n"
            b"To: eco-unit@plm-unit.example\r\n"
            b"Subject: Inbound Spec Change\r\n"
            b"MIME-Version: 1.0\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
            b"Please revise gasket thickness.\r\n"
        )
        res = self.env["mail.thread"].message_process(
            "mrp.eco", raw_email, custom_values={"type_id": self.eco_type.id}
        )
        eco_model = self.env["mrp.eco"]
        inbound_eco = res if isinstance(res, type(eco_model)) else eco_model.browse(res)
        self.assertTrue(inbound_eco.exists())
        self.assertEqual(inbound_eco.type_id, self.eco_type)
        self.assertEqual(inbound_eco.stage_id, self.stage_new)
        self.assertIn("Inbound Spec Change", inbound_eco.name)

        # RBAC: PLM User cannot modify ECO Stages, Types, or Approval Templates
        with self.assertRaises(AccessError):
            self.env["mrp.eco.stage"].with_user(self.plm_user_a).create(
                {"name": "Forbidden", "type_ids": [Command.set([self.eco_type.id])]}
            )
        with self.assertRaises(AccessError):
            self.env["mrp.eco.type"].with_user(self.plm_user_a).create({"name": "Forbidden Type"})
        with self.assertRaises(AccessError):
            self.env["mrp.eco.approval.template"].with_user(self.plm_user_a).create(
                {
                    "name": "Forbidden Tpl",
                    "stage_id": self.stage_new.id,
                    "user_ids": [Command.set([self.plm_user_a.id])],
                }
            )

        # PLM Administrator CAN manage config
        admin_type = (
            self.env["mrp.eco.type"].with_user(self.plm_mgr).create({"name": "Admin Type OK"})
        )
        self.assertTrue(admin_type.exists())

        # Multi-company isolation
        other_co = self.env["res.company"].create({"name": "Other PLM Co"})
        eco_other = self.env["mrp.eco"].create(
            {
                "name": "Other Co ECO",
                "type_id": self.eco_type.id,
                "company_id": other_co.id,
            }
        )
        visible_for_user = (
            self.env["mrp.eco"]
            .with_user(self.plm_user_a)
            .with_context(allowed_company_ids=[self.company.id])
            .search([("id", "=", eco_other.id)])
        )
        self.assertFalse(visible_for_user)

    def test_a10_routing_change_operation_cost(self):
        """A10: routing-change cost add/remove/update-with-previous/unchanged."""
        tmpl = self.env["product.template"].create(
            {"name": "A10 Routing Bounds", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create({"product_tmpl_id": tmpl.id, "product_qty": 1.0})
        # Workcenter costs_hour = 60 so an operation of N minutes costs N.
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "Mill",
                "bom_id": bom.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 20.0,
            }
        )
        op_fast = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Fasten",
                "bom_id": bom.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 30.0,
            }
        )
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "Keep",
                "bom_id": bom.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 10.0,
            }
        )
        eco = self.env["mrp.eco"].create(
            {
                "name": "Routing Cost Bounds",
                "type_id": self.eco_type.id,
                "product_tmpl_id": tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()
        draft = eco.new_bom_id
        draft.operation_ids.filtered(lambda o: o.name == "Mill").write(
            {"time_cycle_manual": 45.0}
        )  # previous 20, new 45 -> +25
        draft.operation_ids.filtered(lambda o: o.name == "Fasten").unlink()  # -30
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "QA Check",
                "bom_id": draft.id,
                "workcenter_id": self.wc_a.id,
                "time_cycle_manual": 50.0,
            }
        )  # +50
        add_line = eco.routing_change_ids.filtered(lambda line: line.change_type == "add")[:1]
        update_line = eco.routing_change_ids.filtered(
            lambda line: line.change_type == "update" and line.operation_id.name == "Mill"
        )[:1]
        remove_line = eco.routing_change_ids.filtered(
            lambda line: line.change_type == "remove"
        )[:1]
        self.assertAlmostEqual(add_line.cost_computed, 50.0, places=2)
        self.assertAlmostEqual(update_line.cost_computed, 25.0, places=2)
        self.assertAlmostEqual(remove_line.cost_computed, -30.0, places=2)
        self.assertAlmostEqual(eco.total_cost, 45.0, places=2)

        # An updated line without a previous operation computes zero.
        unchanged_row = self.env["mrp.eco.routing.change"].new(
            {
                "eco_id": eco.id,
                "change_type": "update",
                "operation_id": op_fast.id,
                "old_operation_id": False,
            }
        )
        unchanged_row._compute_op_cost_delta()
        self.assertAlmostEqual(unchanged_row.cost_computed, 0.0, places=2)

        # A done ECO keeps its stored (frozen) cost instead of recomputing.
        eco.sudo().write({"state": "done"})
        add_line.write({"cost": 7.0})
        update_line.write({"cost": 9.0})
        remove_line.write({"cost": 8.0})
        add_line.invalidate_recordset(["cost_computed"])
        update_line.invalidate_recordset(["cost_computed"])
        remove_line.invalidate_recordset(["cost_computed"])
        self.assertAlmostEqual(add_line.cost_computed, 7.0, places=2)
        self.assertAlmostEqual(update_line.cost_computed, 9.0, places=2)
        self.assertAlmostEqual(remove_line.cost_computed, 8.0, places=2)
