# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests.common import HttpCase, TransactionCase, tagged

from .common import PosEnterpriseCaseMixin


@tagged('post_install', '-at_install')
class TestPosEnterpriseDelta048(TransactionCase, PosEnterpriseCaseMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_pos_enterprise()

    def _two_stage_display(self, config=None, name='PE Two Stage'):
        first = self.env['pos.prep.stage'].create({
            'name': name + ' To cook', 'color': '#C8C9CB', 'alert_timer': 10, 'sequence': 1,
        })
        last = self.env['pos.prep.stage'].create({
            'name': name + ' Completed', 'color': '#59C629', 'alert_timer': 0, 'sequence': 2,
        })
        display = self.env['pos.prep.display'].create({
            'name': name,
            'company_id': self.company.id,
            'pos_config_ids': [Command.set((config or self.pos_config).ids)],
            'stage_ids': [Command.set((first | last).ids)],
        })
        return display, first, last

    def _link_stage_times(self, line, seconds, pos_line):
        line.sudo().write({'last_stage_change': fields.Datetime.now() - timedelta(seconds=seconds)})
        pos_line.sudo().write({'preparation_time': -1, 'service_time': -1})

    def test_r1_two_stage_last_stage_records_preparation_only(self):
        display, first, last = self._two_stage_display()
        order = self._create_order(tracking='R1-201')
        prep_order, line = self._create_prep_line(order, stage=first)
        pos_line = order.lines[:1]
        self._link_stage_times(line, 90, pos_line)
        line.change_prep_line_stage([line.id], direction=1, display_id=display.id)
        line.invalidate_recordset(['stage_id', 'last_stage_id'])
        pos_line.invalidate_recordset(['preparation_time', 'service_time'])
        self.assertEqual(line.stage_id, last)
        self.assertGreaterEqual(pos_line.preparation_time, 60)
        self.assertEqual(pos_line.service_time, -1)
        prep_order.invalidate_recordset(['completion_time'])
        self.assertEqual(prep_order.completion_time, int(pos_line.preparation_time // 60))
        # Ticking off on the last stage of a 2-stage display records no service time.
        line.change_state_status([{'id': line.id, 'todo': False}])
        pos_line.invalidate_recordset(['preparation_time', 'service_time'])
        self.assertEqual(pos_line.service_time, -1)
        self.assertGreaterEqual(pos_line.preparation_time, 0)
        # Moving back to the first stage clears both durations.
        line.change_prep_line_stage([line.id], direction=0, display_id=display.id)
        pos_line.invalidate_recordset(['preparation_time', 'service_time'])
        self.assertEqual(pos_line.preparation_time, -1)
        self.assertEqual(pos_line.service_time, -1)

    def test_r1_three_stage_times_and_completion_recomputation(self):
        order = self._create_order(tracking='R1-202')
        self.env['pos.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': self.product.list_price,
            'price_subtotal': 12.0,
            'price_subtotal_incl': 12.0,
        })
        pos_lines = order.lines
        self.assertEqual(len(pos_lines), 2)
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})
        lines = self.env['pos.prep.line']
        for pos_line in pos_lines:
            lines |= self.env['pos.prep.line'].create({
                'prep_order_id': prep_order.id,
                'pos_order_line_id': pos_line.id,
                'product_id': self.product.id,
                'quantity': 1,
                'stage_id': self.stage_preparing.id,
                'last_stage_id': self.stage_todo.id,
                'todo': True,
                'last_stage_change': fields.Datetime.now() - timedelta(seconds=240),
            })
        # Second-to-last stage records preparation time on both lines.
        lines.change_prep_line_stage(lines.ids, direction=1, display_id=self.display.id)
        for pos_line in pos_lines:
            pos_line.invalidate_recordset(['preparation_time', 'service_time'])
            self.assertGreaterEqual(pos_line.preparation_time, 180)
            self.assertEqual(pos_line.service_time, -1)
        # Last stage records service time and one batch recompute sets completion.
        lines.sudo().write({'last_stage_change': fields.Datetime.now() - timedelta(seconds=240)})
        lines.change_prep_line_stage(lines.ids, direction=1, display_id=self.display.id)
        prep_order.invalidate_recordset(['completion_time'])
        expected = max(
            max(pos_line.preparation_time, 0) + max(pos_line.service_time, 0)
            for pos_line in pos_lines
        )
        self.assertEqual(prep_order.completion_time, int(expected // 60))
        # Negative durations clamp to zero (never shrink the total).
        pos_lines[0].sudo().write({'preparation_time': 120, 'service_time': -1})
        pos_lines[1].sudo().write({'preparation_time': 30, 'service_time': 30})
        prep_order._recompute_completion_time()
        prep_order.invalidate_recordset(['completion_time'])
        self.assertEqual(prep_order.completion_time, 2)

    def test_r1_cancelled_order_keeps_completion_time(self):
        order = self._create_order(tracking='R1-203')
        prep_order, line = self._create_prep_line(order)
        prep_order.sudo().write({'completion_time': 7})
        line.sudo().write({'pos_order_line_id': False, 'quantity': 0, 'cancelled': 0})
        prep_order._recompute_completion_time()
        prep_order.invalidate_recordset(['completion_time'])
        self.assertEqual(prep_order.completion_time, 7)

    def test_r2_display_metrics_scoped_to_linked_configs(self):
        category = self.env['pos.category'].create({'name': 'R2 Category'})
        self.product.product_tmpl_id.pos_categ_ids = [Command.set(category.ids)]
        # A display without linked configuration considers all configurations,
        # so the other configuration's line is linked to it.
        display = self.env['pos.prep.display'].create({
            'name': 'R2 Company A Display',
            'company_id': self.company.id,
            'stage_ids': [Command.set(self.stages.ids)],
        })
        other_config = self.env['pos.config'].create({
            'name': 'R2 Other Counter',
            'company_id': self.company.id,
            'journal_id': self.sale_journal.id,
            'payment_method_ids': [Command.clear()],
        })
        only_other = self.env['pos.prep.display'].create({
            'name': 'R2 Only Other',
            'company_id': self.company.id,
            'pos_config_ids': [Command.set(other_config.ids)],
            'stage_ids': [Command.set(self.stages.ids)],
        })
        other_session = self.env['pos.session'].create({
            'user_id': self.uid,
            'config_id': other_config.id,
        })
        other_order = self.env['pos.order'].create({
            'session_id': other_session.id,
            'company_id': self.company.id,
            'state': 'paid',
            'amount_total': 12.0,
            'amount_paid': 12.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        other_line = self.env['pos.order.line'].create({
            'order_id': other_order.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': 12.0,
            'price_subtotal': 12.0,
            'price_subtotal_incl': 12.0,
        })
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': other_order.id})
        self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'pos_order_line_id': other_line.id,
            'product_id': self.product.id,
            'quantity': 1,
            'stage_id': self.stage_done.id,
            'last_stage_id': self.stage_done.id,
            'todo': True,
            'last_stage_change': fields.Datetime.now() + timedelta(minutes=5),
        })
        # Unlinked display considers all configurations.
        display.invalidate_recordset(['average_time', 'order_count'])
        self.assertGreater(display.average_time, 0)
        # Once linked to self.pos_config, the other config's order is excluded.
        display.write({'pos_config_ids': [Command.set(self.pos_config.ids)]})
        display.invalidate_recordset(['average_time', 'order_count'])
        self.assertEqual(display.average_time, 0)
        # A display linked to the other config includes that config's order.
        only_other.invalidate_recordset(['average_time', 'order_count'])
        self.assertGreater(only_other.average_time, 0)
        # A display linked to a config with no completed order reports 0.
        empty_config = self.env['pos.config'].create({
            'name': 'R2 Empty Counter',
            'company_id': self.company.id,
            'journal_id': self.sale_journal.id,
            'payment_method_ids': [Command.clear()],
        })
        empty_display = self.env['pos.prep.display'].create({
            'name': 'R2 Empty Display',
            'company_id': self.company.id,
            'pos_config_ids': [Command.set(empty_config.ids)],
            'stage_ids': [Command.set(self.stages.ids)],
        })
        empty_display.invalidate_recordset(['average_time', 'order_count'])
        self.assertEqual(empty_display.average_time, 0)

    def test_r2_controller_uses_first_linked_config(self):
        other_config = self.env['pos.config'].create({
            'name': 'R2 Second Counter',
            'company_id': self.company.id,
            'journal_id': self.sale_journal.id,
            'payment_method_ids': [Command.clear()],
        })
        self.display.write({'pos_config_ids': [Command.set([self.pos_config.id, other_config.id])]})
        self.assertEqual(self.display.pos_config_ids[:1], self.pos_config)


@tagged('post_install', '-at_install')
class TestPosEnterpriseDelta048Http(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_company = cls.env.company
        cls.test_stage = cls.env['pos.prep.stage'].create({
            'name': 'R2 HTTP Stage',
            'sequence': 1,
        })
        cls.test_display = cls.env['pos.prep.display'].create({
            'name': 'R2 HTTP No Config Display',
            'company_id': cls.test_company.id,
            'stage_ids': [Command.set(cls.test_stage.ids)],
        })

    def test_r2_screen_url_no_config_identifier(self):
        self.authenticate('admin', 'admin')
        response = self.url_open(
            f'/pos_preparation_display/web/?display_id={self.test_display.id}',
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('R2 HTTP No Config Display', response.text)
