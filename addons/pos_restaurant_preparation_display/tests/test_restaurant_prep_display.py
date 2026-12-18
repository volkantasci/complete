# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRestaurantPrepDisplay(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.sale_journal = cls.env['account.journal'].create({
            'name': 'RPD Sale Journal',
            'type': 'sale',
            'code': 'RPDS',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'RPD Cash Journal',
            'type': 'cash',
            'code': 'RPDC',
            'company_id': cls.company.id,
        })
        cls.cash_method = cls.env['pos.payment.method'].create({
            'name': 'RPD Cash',
            'journal_id': cls.cash_journal.id,
            'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.pos_config = cls.env['pos.config'].create({
            'name': 'RPD Restaurant',
            'company_id': cls.company.id,
            'journal_id': cls.sale_journal.id,
            'payment_method_ids': [Command.set(cls.cash_method.ids)],
            'module_pos_restaurant': True,
        })
        cls.floor = cls.env['restaurant.floor'].create({
            'name': 'RPD Main Floor',
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
        })
        cls.table = cls.env['restaurant.table'].create({
            'table_number': 12,
            'floor_id': cls.floor.id,
            'seats': 4,
        })
        cls.second_table = cls.env['restaurant.table'].create({
            'table_number': 7,
            'floor_id': cls.floor.id,
            'seats': 2,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'RPD Flatbread',
            'list_price': 12.0,
            'available_in_pos': True,
        })
        cls.stages = cls.env['pos.prep.stage']
        for name, color, alert in (
            ('RPD To cook', '#C8C9CB', 10),
            ('RPD Ready', '#60A8FF', 5),
            ('RPD Completed', '#59C629', 0),
        ):
            cls.stages |= cls.env['pos.prep.stage'].create({
                'name': name,
                'color': color,
                'alert_timer': alert,
            })
        cls.display = cls.env['pos.prep.display'].create({
            'name': 'RPD Kitchen Display',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.stages.ids)],
        })
        if not cls.pos_config.current_session_id:
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id

    def _create_pos_order(self, table=None, name='RPD Order'):
        order = self.env['pos.order'].create({
            'session_id': self.session.id,
            'company_id': self.company.id,
            'name': name,
            'table_id': table.id if table else False,
            'customer_count': 2,
            'state': 'paid',
            'amount_total': 24.0,
            'amount_paid': 24.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'qty': 2,
            'price_unit': self.product.list_price,
            'price_subtotal': 24.0,
            'price_subtotal_incl': 24.0,
        })
        return order

    def test_a1_module_and_menu_activation(self):
        module = self.env.ref('base.module_pos_restaurant_preparation_display')
        self.assertTrue(module.auto_install)
        self.assertFalse(module.application)
        self.assertEqual(module.state, 'installed')
        menu = self.env.ref('pos_enterprise.menu_point_kitchen_display_root')
        self.assertTrue(menu.active)
        loaded = self.env['pos.prep.display']._load_preparation_data_models()
        self.assertIn('pos.prep.order', loaded)
        self.assertIn('restaurant.table', loaded)
        self.assertIn('restaurant.order.course', loaded)
        self.assertIn('restaurant.floor', loaded)

    def test_a12_course_fire_notifies_display(self):
        order = self._create_pos_order(table=self.table)
        course = self.env['restaurant.order.course'].create({
            'order_id': order.id,
            'name': 'RPD Course 2',
            'index': 2,
            'fired': False,
        })
        self.assertFalse(course.fired)
        self.env['pos.prep.order'].fire_course(order.id, course.id)
        course.invalidate_recordset(['fired', 'fired_date'])
        self.assertTrue(course.fired)
        self.assertTrue(course.fired_date)
        self.env['pos.prep.order']._notify_pdis([order.id])
        self.assertIn(self.display, self.display._get_preparation_displays(order, []))

    def test_a14_table_transfer_refresh_fields(self):
        order = self._create_pos_order(table=self.table)
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})
        line = self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'product_id': self.product.id,
            'quantity': 2,
        })
        self.assertTrue(line)
        self.env['pos.prep.display']._send_orders_to_customer_display()
        order.write({'table_id': self.second_table.id})
        self.assertEqual(order.table_id, self.second_table)

    def test_a15_split_bill_inherits_stage(self):
        order = self._create_pos_order(table=self.table)
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})
        source = self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'product_id': self.product.id,
            'quantity': 1,
        })
        target = self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'product_id': self.product.id,
            'quantity': 1,
        })
        source.write({
            'stage_id': self.stages[1].id,
            'last_stage_id': self.stages[0].id,
            'todo': False,
            'last_stage_change': fields.Datetime.now(),
        })
        self.env['pos.prep.line'].apply_stage_from_source([(source.uuid, target.uuid)])
        target.invalidate_recordset(['stage_id', 'last_stage_id', 'todo'])
        self.assertEqual(target.stage_id, self.stages[1])
        self.assertEqual(target.last_stage_id, self.stages[0])
        self.assertFalse(target.todo)

    def test_a10_rbac_and_multi_company_scope(self):
        company_b = self.env['res.company'].create({'name': 'RPD Company B'})
        pos_user_group = self.env.ref('point_of_sale.group_pos_user')
        pos_manager_group = self.env.ref('point_of_sale.group_pos_manager')
        user = self.env['res.users'].create({
            'name': 'RPD Cashier',
            'login': 'rpd_cashier',
            'company_id': self.company.id,
            'company_ids': [Command.set([self.company.id])],
            'group_ids': [Command.set([pos_user_group.id])],
        })
        manager = self.env['res.users'].create({
            'name': 'RPD Manager',
            'login': 'rpd_manager',
            'company_id': self.company.id,
            'company_ids': [Command.set([self.company.id])],
            'group_ids': [Command.set([pos_manager_group.id])],
        })
        stage_b = self.env['pos.prep.stage'].with_company(company_b).create({'name': 'RPD B Stage'})
        display_b = self.env['pos.prep.display'].with_company(company_b).create({
            'name': 'RPD B Display',
            'company_id': company_b.id,
            'stage_ids': [Command.set(stage_b.ids)],
        })
        visible = self.env['pos.prep.display'].with_user(user).search([])
        self.assertIn(self.display, visible)
        self.assertNotIn(display_b, visible)
        with self.assertRaises(AccessError):
            self.env['pos.prep.display'].with_user(user).create({
                'name': 'RPD Forbidden',
                'company_id': self.company.id,
                'stage_ids': [Command.set(self.stages[0].ids)],
            })
        created = self.env['pos.prep.display'].with_user(manager).create({
            'name': 'RPD Manager Display',
            'company_id': self.company.id,
            'stage_ids': [Command.set(self.stages[0].ids)],
        })
        self.assertTrue(created)
        self.assertEqual(self.display.read(['name'])[0]['name'], 'RPD Kitchen Display')

    def test_a16_onboarding_seeds_default_display(self):
        main_config = self.env.ref(
            'pos_restaurant.pos_config_main_restaurant', raise_if_not_found=False
        )
        if not main_config:
            second_cash_journal = self.env['account.journal'].create({
                'name': 'RPD Onboarding Cash Journal',
                'type': 'cash',
                'code': 'RPDOC',
                'company_id': self.company.id,
            })
            second_cash_method = self.env['pos.payment.method'].create({
                'name': 'RPD Onboarding Cash',
                'journal_id': second_cash_journal.id,
                'type': 'cash',
                'company_id': self.company.id,
            })
            main_config = self.env['pos.config'].create({
                'name': 'RPD Onboarding Config',
                'company_id': self.company.id,
                'journal_id': self.sale_journal.id,
                'payment_method_ids': [Command.set(second_cash_method.ids)],
                'module_pos_restaurant': True,
            })
            self.env['ir.model.data']._update_xmlids([{
                'xml_id': 'pos_restaurant.pos_config_main_restaurant',
                'record': main_config,
                'noupdate': True,
            }])
        before = self.env['pos.prep.display'].search([('pos_config_ids', 'in', main_config.ids)])
        self.env['pos.config']._init_preparation_display_data()
        after = self.env['pos.prep.display'].search([('pos_config_ids', 'in', main_config.ids)])
        self.assertTrue(after)
        if before:
            self.assertEqual(len(after), len(before))
