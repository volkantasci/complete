# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityWorksheetR1Acceptance(TransactionCase):
    """Wave R1 A18: the worksheet extension keeps its worksheet branch in sequence order."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["quality.alert.team"].create({"name": "R1 WS QA Team"})
        cls.picking_type_in = cls.env.ref("stock.picking_type_in")
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.stock_loc = cls.env.ref("stock.stock_location_stock")
        cls.passfail = cls.env.ref("quality.test_type_passfail")
        cls.ws_type = cls.env.ref("quality_control_worksheet.test_type_worksheet")
        cls.product = cls.env["product.product"].create(
            {"name": "R1 WS Bearing", "type": "consu", "is_storable": True}
        )
        cls.template = cls.env["worksheet.template"].create(
            {
                "name": "R1 Receiving Sheet",
                "res_model": "quality.check",
                "worksheet_properties_definition": [
                    {"name": "seal", "type": "boolean", "string": "Seal Intact"},
                ],
            }
        )

    def _point(self, title, sequence, test_type, **extra):
        return self.env["quality.point"].create(
            {
                "title": title,
                "sequence": sequence,
                "apply_to": "products",
                "product_ids": [Command.set([self.product.id])],
                "picking_type_ids": [Command.set([self.picking_type_in.id])],
                "measure_frequency_type": "all",
                "test_type_id": test_type.id,
                "team_id": self.team.id,
                **extra,
            }
        )

    def _picking(self):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type_in.id,
                "location_id": self.supplier_loc.id,
                "location_dest_id": self.stock_loc.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "location_id": self.supplier_loc.id,
                            "location_dest_id": self.stock_loc.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        return picking

    def test_a18_worksheet_branch_follows_sequence_order(self):
        worksheet_point = self._point(
            "R1 Worksheet Check", 2, self.ws_type,
            worksheet_template_id=self.template.id,
        )
        self._point("R1 Pass Fail Check", 1, self.passfail)
        picking = self._picking()
        checks = picking.quality_check_ids
        self.assertEqual(len(checks), 2)
        pf_check = checks.filtered(
            lambda c: c.point_id.measure_on != 'operation' and c.test_type != 'worksheet'
        )
        ws_check = checks.filtered(lambda c: c.point_id == worksheet_point)
        self.assertTrue(pf_check and ws_check)
        # The collection order (id desc) would show the worksheet check first;
        # the sequence order must show the pass-fail check (sequence 1) first.
        self.assertGreater(ws_check.id, pf_check.id)

        # The wizard opens on the lower-sequence pass-fail check.
        first_action = picking.check_quality()
        self.assertEqual(first_action["res_model"], "quality.check.wizard")
        wizard = self.env["quality.check.wizard"].browse(first_action["res_id"])
        self.assertEqual(wizard.current_check_id, pf_check)
        self.assertEqual(wizard.check_ids.ids, [pf_check.id, ws_check.id])

        # Passing it advances to the worksheet check and keeps the worksheet modal branch.
        next_action = wizard.do_pass()
        self.assertEqual(next_action["res_model"], "quality.check")
        self.assertEqual(next_action['res_id'], ws_check.id)
        self.assertEqual(next_action['target'], 'new')
        self.assertEqual(next_action['context'].get('quality_wizard_id'), wizard.id)
        self.assertEqual(next_action['context'].get('default_current_check_id'), ws_check.id)

        # With only worksheet checks, the wizard opens the worksheet straight away.
        self._point(
            "R1 Worksheet Only", 1, self.ws_type,
            worksheet_template_id=self.template.id,
            product_ids=[Command.set([self.product.id])],
        )
        picking2 = self._picking()
        ws_only = picking2.quality_check_ids.filtered(lambda c: c.test_type == 'worksheet')
        self.assertTrue(ws_only)
        first_ws = ws_only.filtered(lambda c: c.point_id.sequence == 1)
        direct = ws_only.action_open_quality_check_wizard()
        self.assertEqual(direct["res_model"], "quality.check")
        self.assertEqual(direct['res_id'], first_ws.id)
