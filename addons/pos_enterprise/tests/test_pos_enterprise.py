# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, tagged

from .common import PosEnterpriseCaseMixin


@tagged('post_install', '-at_install')
class TestPosEnterprise(TransactionCase, PosEnterpriseCaseMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_pos_enterprise()

    def test_a2_display_routing_config_and_category(self):
        category = self.env['pos.category'].create({'name': 'PE Drinks'})
        self.product.product_tmpl_id.pos_categ_ids = [Command.set(category.ids)]
        station = self.env['pos.prep.display'].create({
            'name': 'PE Bar Station',
            'company_id': self.company.id,
            'pos_config_ids': [Command.set(self.pos_config.ids)],
            'category_ids': [Command.set(category.ids)],
            'stage_ids': [Command.set(self.stages.ids)],
        })
        order = self._create_order(tracking='PE-201')
        matched = self.env['pos.prep.display']._get_preparation_displays(order, [category.id])
        self.assertIn(station, matched)
        self.assertIn(self.display, matched - station)
        other_config = self.env['pos.config'].create({
            'name': 'PE Other',
            'company_id': self.company.id,
            'journal_id': self.sale_journal.id,
            'payment_method_ids': [Command.clear()],
        })
        other_display = self.env['pos.prep.display'].create({
            'name': 'PE Other Display',
            'company_id': self.company.id,
            'pos_config_ids': [Command.set(other_config.ids)],
            'stage_ids': [Command.set(self.stages.ids)],
        })
        self.env.invalidate_all()
        matched_other = self.env['pos.prep.display']._get_preparation_displays(order, [category.id])
        self.assertNotIn(other_display, matched_other)
        self.assertIn(station, self.env['pos.prep.display']._get_preparation_displays(order, []))
        other_category = self.env['pos.category'].create({'name': 'PE Other Cat'})
        self.assertNotIn(
            station,
            self.env['pos.prep.display']._get_preparation_displays(
                order, [other_category.id]
            ),
        )

    def test_a2_display_constraints(self):
        with self.assertRaises(ValidationError):
            self.env['pos.prep.display'].create({
                'name': 'PE No Stages',
                'company_id': self.company.id,
            })
        with self.assertRaises(ValidationError):
            self.display.write({'clear_time_interval': 0})
        with self.assertRaises(ValidationError):
            self.display.write({'clear_time_interval': -5})
        order = self._create_order(tracking='PE-202')
        _prep_order, line = self._create_prep_line(order)
        self.assertTrue(line.prep_display_ids)
        with self.assertRaises(ValidationError):
            self.display.write({'stage_ids': [Command.set(self.stage_todo.ids)]})

    def test_a2_stage_lifecycle_and_times(self):
        order = self._create_order(tracking='PE-203')
        prep_order, line = self._create_prep_line(order)
        pos_line = order.lines[:1]
        self.assertEqual(pos_line.preparation_time, -1)
        self.assertEqual(pos_line.service_time, -1)
        line.change_state_status([{'id': line.id, 'todo': False}])
        self.assertFalse(line.todo)
        pos_line.invalidate_recordset(['preparation_time'])
        self.assertGreaterEqual(pos_line.preparation_time, 0)
        line.change_state_status([{'id': line.id, 'todo': True}])
        pos_line.invalidate_recordset(['preparation_time'])
        self.assertEqual(pos_line.preparation_time, -1)
        line.change_prep_line_stage([line.id], direction=1)
        self.assertEqual(line.stage_id, self.stage_preparing)
        line.change_prep_line_stage([line.id], direction=1)
        self.assertEqual(line.stage_id, self.stage_ready)
        line.change_prep_line_stage([line.id], direction=1)
        self.assertEqual(line.stage_id, self.stage_done)
        self.assertTrue(line.is_last_stage)
        self.assertGreaterEqual(prep_order.completion_time, 0)
        pos_line.invalidate_recordset(['preparation_time', 'service_time'])
        self.assertGreaterEqual(pos_line.service_time, 0)
        line.change_prep_line_stage([line.id], direction=0)
        self.assertEqual(line.stage_id, self.stage_todo)
        pos_line.invalidate_recordset(['preparation_time', 'service_time'])
        self.assertEqual(pos_line.preparation_time, -1)
        self.assertEqual(pos_line.service_time, -1)

    def test_a2_archive_final_stage(self):
        order = self._create_order(tracking='PE-204')
        _prep_order, line = self._create_prep_line(order, stage=self.stage_done)
        line.invalidate_recordset(['prep_display_ids', 'stage_id', 'todo'])
        self.assertIn(line, self.display.get_preparation_display_orders())
        line.change_state_status([{'id': line.id, 'todo': False}])
        self.assertNotIn(line, self.display.get_preparation_display_orders())
        self.assertTrue(order.exists())

    def test_a2_printer_type_guard(self):
        printer = self.env['pos.printer'].create({
            'name': 'PE Kitchen Printer',
            'printer_type': 'epson_epos',
            'use_type': 'preparation',
            'printer_ip': '192.168.1.50',
        })
        self.display.write({'printer_ids': [Command.set(printer.ids)]})
        with self.assertRaises(ValidationError):
            printer.write({'use_type': 'receipt'})

    def test_a2_reset_and_wizard(self):
        order = self._create_order(tracking='PE-205')
        _prep_order, line = self._create_prep_line(order, stage=self.stage_ready)
        self.display.reset()
        line.invalidate_recordset(['stage_id', 'todo'])
        self.assertFalse(line.stage_id)
        self.assertFalse(line.todo)
        self.assertTrue(order.exists())
        order2 = self._create_order(tracking='PE-206')
        _prep2, line2 = self._create_prep_line(order2, stage=self.stage_ready)
        wizard = self.env['pos.preparation.display.reset.wizard'].with_context(
            prep_display_id=self.display.id
        ).create({'prep_display_id': self.display.id})
        wizard.reset_all_orders()
        self.assertFalse(line2.stage_id)

    def test_a3_report_and_cleanup(self):
        order = self._create_order(tracking='PE-301')
        pos_line = order.lines[:1]
        pos_line.sudo().write({'preparation_time': 120})
        order2 = self._create_order(tracking='PE-302')
        order2.lines[:1].sudo().write({'preparation_time': -1})
        rows = self.env['preparation.time.report'].search([('order_id', '=', order.id)])
        self.assertEqual(len(rows), 1)  # pdis
        self.assertEqual(rows.preparation_time, 120)
        valid_hours = tuple(f'{hour:02d}:00' for hour in range(24))
        self.assertIn(rows.order_hour, valid_hours)
        self.assertFalse(self.env['preparation.time.report'].search([('order_id', '=', order2.id)]))
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis
        self.env.cr.execute(
            "UPDATE pos_prep_order SET write_date = NOW() - INTERVAL '30 hours' WHERE id = %s",
            (prep_order.id,),
        )
        self.env['pos.prep.order']._clean_preparation_data()
        self.assertFalse(prep_order.exists())

    def test_a13_pos_order_form_view_and_fields(self):
        view = self.env.ref('pos_enterprise.view_pos_pos_form')
        self.assertIn('preparation_time', view.arch_db)
        self.assertIn('service_time', view.arch_db)
        order = self._create_order(tracking='PE-401')
        order.lines[:1].sudo().write({'preparation_time': 60, 'service_time': 30})
        order.invalidate_recordset(['avg_preparation_time', 'avg_service_time'])
        self.assertEqual(order.avg_preparation_time, 60)
        self.assertEqual(order.avg_service_time, 30)
        order2 = self._create_order(tracking='PE-402')
        self.assertEqual(order2.avg_preparation_time, -1)
        self.assertEqual(order2.avg_service_time, -1)

    def test_a10_rbac_and_multi_company(self):
        company_b = self.env['res.company'].create({'name': 'PE Company B'})
        pos_user_group = self.env.ref('point_of_sale.group_pos_user')
        pos_manager_group = self.env.ref('point_of_sale.group_pos_manager')
        user = self.env['res.users'].create({
            'name': 'PE Cashier',
            'login': 'pe_cashier',
            'company_id': self.company.id,
            'company_ids': [Command.set([self.company.id])],
            'group_ids': [Command.set([pos_user_group.id])],
        })
        manager = self.env['res.users'].create({
            'name': 'PE Manager',
            'login': 'pe_manager',
            'company_id': self.company.id,
            'company_ids': [Command.set([self.company.id])],
            'group_ids': [Command.set([pos_manager_group.id])],
        })
        stage_b = self.env['pos.prep.stage'].with_company(company_b).create({'name': 'PE B Stage'})
        display_b = self.env['pos.prep.display'].with_company(company_b).create({
            'name': 'PE B Display',
            'company_id': company_b.id,
            'stage_ids': [Command.set(stage_b.ids)],
        })
        visible = self.env['pos.prep.display'].with_user(user).search([])
        self.assertIn(self.display, visible)
        self.assertNotIn(display_b, visible)
        with self.assertRaises(AccessError):
            self.env['pos.prep.display'].with_user(user).create({
                'name': 'PE Forbidden',
                'company_id': self.company.id,
                'stage_ids': [Command.set(self.stages[0].ids)],
            })
        created = self.env['pos.prep.display'].with_user(manager).create({
            'name': 'PE Manager Display',
            'company_id': self.company.id,
            'stage_ids': [Command.set(self.stages[0].ids)],
        })
        self.assertTrue(created)
        self.assertTrue(self.env['pos.prep.stage'].with_user(user).search([]))
        report_order = self._create_order(tracking='PE-901')
        report_order.lines[:1].sudo().write({'preparation_time': 60})
        report_rows = self.env['preparation.time.report'].sudo().search([])
        self.assertTrue(report_rows)
        self.assertTrue(
            self.env['preparation.time.report'].with_user(user).search(
                [('order_id', '=', report_order.id)]
            )
        )
        session_b = self.env['pos.session'].create({
            'user_id': self.env.uid,
            'config_id': self.env['pos.config'].with_company(company_b).create({
                'name': 'PE B Counter',
                'company_id': company_b.id,
                'journal_id': self.env['account.journal'].with_company(company_b).create({
                    'name': 'PE B Sale',
                    'type': 'sale',
                    'code': 'PEBS',
                    'company_id': company_b.id,
                }).id,
                'payment_method_ids': [Command.clear()],
            }).id,
        })
        order_b = self.env['pos.order'].create({
            'session_id': session_b.id,
            'company_id': company_b.id,
            'state': 'paid',
            'amount_total': 1.0,
            'amount_paid': 1.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis
            'order_id': order_b.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': 1.0,
            'price_subtotal': 1.0,
            'price_subtotal_incl': 1.0,
            'preparation_time': 30,
        })
        self.assertFalse(
            self.env['preparation.time.report'].with_user(user).search(
                [('order_id', '=', order_b.id)]
            )
        )
        with self.assertRaises(AccessError):
            self.env['pos.prep.stage'].with_user(user).create({'name': 'PE Forbidden Stage'})
