# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityR1Acceptance(TransactionCase):
    """Wave R1 quality deltas: A18 wizard order, A19 transfer scope/report, A21 form sequence."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["quality.alert.team"].create({"name": "R1 QA Team"})
        cls.picking_type_in = cls.env.ref("stock.picking_type_in")
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.stock_loc = cls.env.ref("stock.stock_location_stock")
        cls.passfail = cls.env.ref("quality.test_type_passfail")
        cls.product_a = cls.env["product.product"].create(
            {"name": "R1 Valve A", "type": "consu", "is_storable": True}
        )
        cls.product_b = cls.env["product.product"].create(
            {"name": "R1 Valve B", "type": "consu", "is_storable": True}
        )

    def _make_point(self, title, sequence, measure_on, product, picking_type=None):
        return self.env["quality.point"].create(
            {
                "title": title,
                "sequence": sequence,
                "measure_on": measure_on,
                "apply_to": "products",
                "product_ids": [Command.set([product.id])],
                "picking_type_ids": [Command.set([(picking_type or self.picking_type_in).id])],
                "measure_frequency_type": "all",
                "test_type_id": self.passfail.id,
                "team_id": self.team.id,
            }
        )

    def _make_picking(self, product, qty=2.0):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type_in.id,
                "location_id": self.supplier_loc.id,
                "location_dest_id": self.stock_loc.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "uom_id": product.uom_id.id,
                            "location_id": self.supplier_loc.id,
                            "location_dest_id": self.stock_loc.id,
                        }
                    )
                ],
            }
        )
        return picking

    def test_a18_multi_check_wizard_follows_point_sequence(self):
        # Two points on the receipt operation type, created in reverse sequence order:
        # the move-line point (sequence 2) first, the product point (sequence 1) after.
        point_second = self._make_point("R1 Qty Level", 2, "move_line", self.product_a)
        point_first = self._make_point("R1 Product Level", 1, "product", self.product_a)
        picking = self._make_picking(self.product_a)
        picking.action_confirm()
        checks = picking.quality_check_ids
        self.assertEqual(len(checks), 2)
        first_check = checks.filtered(lambda c: c.point_id == point_first)
        second_check = checks.filtered(lambda c: c.point_id == point_second)
        self.assertTrue(first_check and second_check)
        # The checks were created through the point search: lower sequence first.
        self.assertLess(first_check.id, second_check.id)

        action = picking.check_quality()
        self.assertEqual(action["res_model"], "quality.check.wizard")
        wizard = self.env["quality.check.wizard"].browse(action["res_id"])
        self.assertEqual(wizard.current_check_id, first_check)
        self.assertEqual(wizard.position_current_check, 1)
        self.assertEqual(wizard.nb_checks, 2)
        self.assertEqual(wizard.check_ids.ids, [first_check.id, second_check.id])

        # After passing the lower-sequence check the wizard moves to the higher one.
        next_action = wizard.do_pass()
        self.assertEqual(next_action["res_model"], "quality.check.wizard")
        self.assertEqual(wizard.current_check_id, second_check)
        self.assertEqual(wizard.position_current_check, 2)
        self.assertEqual(first_check.quality_state, 'pass')

        # Launching from a specific check starts on that check.
        picking2 = self._make_picking(self.product_a)
        picking2.action_confirm()
        checks2 = picking2.quality_check_ids
        target = checks2.filtered(lambda c: c.point_id == point_second)
        action2 = checks2.with_context(
            current_check_id=target.id
        ).action_open_quality_check_wizard()
        wizard2 = self.env["quality.check.wizard"].browse(action2["res_id"])
        self.assertEqual(wizard2.current_check_id, target)
        self.assertEqual(wizard2.position_current_check, 2)

    def test_a19_picking_checks_to_do_are_per_transfer(self):
        self._make_point("R1 Picking A", 1, "product", self.product_a)
        self._make_point("R1 Picking B", 1, "product", self.product_b)
        picking_a = self._make_picking(self.product_a)
        picking_b = self._make_picking(self.product_b)
        picking_a.action_confirm()
        picking_b.action_confirm()
        batch = self.env['stock.picking.batch'].create(
            {
                "picking_ids": [Command.set([picking_a.id, picking_b.id])],
                "picking_type_id": self.picking_type_in.id,
            }
        )
        # Each transfer's pending checks only hold that transfer's own checks.
        checks_a = picking_a._get_quality_checks_to_do()
        checks_b = picking_b._get_quality_checks_to_do()
        self.assertTrue(checks_a)
        self.assertTrue(checks_b)
        self.assertEqual(checks_a.mapped('picking_id'), picking_a)
        self.assertEqual(checks_b.mapped('picking_id'), picking_b)
        self.assertFalse(checks_a & checks_b)
        batch_checks = batch._get_quality_checks_to_do()
        self.assertEqual(set(batch_checks.ids), set((checks_a | checks_b).ids))

        # The wizard launched from the batch opens on the sequence-ordered chain.
        action = batch.action_open_quality_check_wizard()
        wizard = self.env["quality.check.wizard"].browse(action["res_id"])
        self.assertEqual(set(wizard.check_ids.ids), set((checks_a | checks_b).ids))

    def test_a19_worksheet_report_requires_check_read_access(self):
        self._make_point("R1 Report Point", 1, "product", self.product_a)
        picking = self._make_picking(self.product_a)
        picking.action_confirm()
        check = picking.quality_check_ids
        check.write({'title': 'R1 Report Title', 'additional_note': 'R1 private remark'})
        portal = self.env['res.users'].create(
            {
                "name": "R1 Portal Visitor",
                "login": "r1_quality_portal_visitor",
                "email": "r1_quality_portal@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
            }
        )
        with self.assertRaises(AccessError) as caught:
            self.env['ir.actions.report'].with_user(portal)._render_qweb_html(
                "quality_control.report_quality_check", check.ids
            )
        self.assertNotIn('R1 Report Title', str(caught.exception))
        self.assertNotIn('R1 private remark', str(caught.exception))

        # A user who can read the checks renders the baseline worksheet heading and data.
        quality_user = self.env['res.users'].create(
            {
                "name": "R1 Quality Reader",
                "login": "r1_quality_reader",
                "email": "r1_quality_reader@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id,
                                          self.env.ref("quality.group_quality_user").id])],
            }
        )
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        html, _kind = self.env['ir.actions.report'].with_user(quality_user)._render_qweb_html(
            "quality_control.report_quality_check", check.ids
        )
        rendered = html.decode()
        self.assertIn('Quality Inspection Report', rendered)
        self.assertIn(check.name, rendered)
        self.assertIn('R1 Report Title', rendered)

    def test_a21_control_point_form_loads_hidden_sequence(self):
        point = self._make_point("R1 Form Point", 7, "product", self.product_a)
        form_view = self.env.ref("quality_control.quality_point_view_form")
        arch = self.env['quality.point'].get_view(view_id=form_view.id, view_type='form')['arch']
        self.assertIn('name="sequence"', arch)
        self.assertIn('invisible="True" name="sequence"', arch)
        # The visible form keeps the baseline groups and tabs; sequence stays hidden.
        self.assertIn('name="apply_to"', arch)
        self.assertIn('name="measure_on"', arch)
        self.assertIn('name="message_if_failure"', arch)
        self.assertNotIn('widget="handle"', arch)
        # The list keeps the sequence handle column as the first column.
        list_view = self.env.ref("quality_control.quality_point_view_list")
        list_arch = self.env['quality.point'].get_view(
            view_id=list_view.id, view_type='list'
        )['arch']
        self.assertIn('<field widget="handle" name="sequence"/>', list_arch)
        # The sequence field stays loadable for the form data of the point.
        self.assertEqual(point.sequence, 7)
        self.assertEqual(point.web_read({'sequence': {}})[0]['sequence'], 7)
