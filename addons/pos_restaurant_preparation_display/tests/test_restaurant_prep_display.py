# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields  # pdis-bridge
from odoo.exceptions import AccessError  # pdis-bridge
from odoo.tests.common import TransactionCase, tagged  # pdis-bridge


@tagged('post_install', '-at_install')
class TestRestaurantPrepDisplay(TransactionCase):  # pdis-bridge
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # pdis-bridge
        cls.sale_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'RPD Sale Journal',  # pdis-bridge
            'type': 'sale',
            'code': 'RPDS',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'RPD Cash Journal',  # pdis-bridge
            'type': 'cash',
            'code': 'RPDC',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'RPD Cash',
            'journal_id': cls.cash_journal.id,  # pdis-bridge
            'type': 'cash',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.pos_config = cls.env['pos.config'].create({  # pdis-bridge
            'name': 'RPD Restaurant',
            'company_id': cls.company.id,  # pdis-bridge
            'journal_id': cls.sale_journal.id,  # pdis-bridge
            'payment_method_ids': [Command.set(cls.cash_method.ids)],  # pdis-bridge
            'module_pos_restaurant': True,  # pdis-bridge
        })
        cls.floor = cls.env['restaurant.floor'].create({  # pdis-bridge
            'name': 'RPD Main Floor',
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
        })
        cls.table = cls.env['restaurant.table'].create({  # pdis-bridge
            'table_number': 12,
            'floor_id': cls.floor.id,
            'seats': 4,
        })
        cls.second_table = cls.env['restaurant.table'].create({  # pdis-bridge
            'table_number': 7,
            'floor_id': cls.floor.id,
            'seats': 2,
        })
        cls.product = cls.env['product.product'].create({  # pdis-bridge
            'name': 'RPD Flatbread',
            'list_price': 12.0,
            'available_in_pos': True,
        })
        cls.stages = cls.env['pos.prep.stage']  # pdis-bridge
        for name, color, alert in (  # pdis-bridge
            ('RPD To cook', '#C8C9CB', 10),
            ('RPD Ready', '#60A8FF', 5),
            ('RPD Completed', '#59C629', 0),
        ):
            cls.stages |= cls.env['pos.prep.stage'].create({  # pdis-bridge
                'name': name,
                'color': color,
                'alert_timer': alert,
            })
        cls.display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'RPD Kitchen Display',  # pdis-bridge
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set(cls.stages.ids)],  # pdis-bridge
        })
        if not cls.pos_config.current_session_id:  # pdis-bridge
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id  # pdis-bridge

    def _create_pos_order(self, table=None, name='RPD Order'):  # pdis-bridge
        order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'name': name,
            'table_id': table.id if table else False,  # pdis-bridge
            'customer_count': 2,
            'state': 'paid',
            'amount_total': 24.0,
            'amount_paid': 24.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis-bridge
            'order_id': order.id,
            'product_id': self.product.id,  # pdis-bridge
            'qty': 2,
            'price_unit': self.product.list_price,  # pdis-bridge
            'price_subtotal': 24.0,
            'price_subtotal_incl': 24.0,  # pdis-bridge
        })
        return order

    def test_a1_module_and_menu_activation(self):  # pdis-bridge
        module = self.env.ref('base.module_pos_restaurant_preparation_display')  # pdis-bridge
        self.assertTrue(module.auto_install)  # pdis-bridge
        self.assertFalse(module.application)  # pdis-bridge
        self.assertEqual(module.state, 'installed')  # pdis-bridge
        menu = self.env.ref('pos_enterprise.menu_point_kitchen_display_root')  # pdis-bridge
        self.assertTrue(menu.active)  # pdis-bridge
        loaded = self.env['pos.prep.display']._load_preparation_data_models()  # pdis-bridge
        self.assertIn('pos.prep.order', loaded)  # pdis-bridge
        self.assertIn('restaurant.table', loaded)  # pdis-bridge
        self.assertIn('restaurant.order.course', loaded)  # pdis-bridge
        self.assertIn('restaurant.floor', loaded)  # pdis-bridge

    def test_a5_emptied_source_line_kept_with_cleared_stages(self):  # pdis-bridge
        order = self._create_pos_order(table=self.table, name='RPD Split Order')  # pdis-bridge
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        source = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
            'cancelled': 1,
            'stage_id': self.stages[1].id,  # pdis-bridge
            'last_stage_id': self.stages[0].id,  # pdis-bridge
            'todo': False,
            'last_stage_change': fields.Datetime.now(),  # pdis-bridge
            'prep_display_ids': [Command.set(self.display.ids)],
        })
        target = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
        })
        self.env['pos.prep.line'].apply_stage_from_source([(source.uuid, target.uuid)])
        source.invalidate_recordset(['stage_id', 'last_stage_id'])
        target.invalidate_recordset(['stage_id', 'last_stage_id', 'todo'])
        # The emptied source line is kept with cleared stage links.
        self.assertTrue(source.exists())
        self.assertFalse(source.stage_id)
        self.assertFalse(source.last_stage_id)
        self.assertEqual(source.prep_order_id, prep_order)
        # The new line takes over the source's stage progression and displays.
        self.assertEqual(target.stage_id, self.stages[1])
        self.assertEqual(target.last_stage_id, self.stages[0])
        self.assertFalse(target.todo)
        self.assertIn(self.display, target.prep_display_ids)
        # The display's open domain lists the new line and not the emptied source.
        open_lines = self.display.get_preparation_display_orders()
        self.assertIn(target, open_lines)
        self.assertNotIn(source, open_lines)

    def test_a12_course_fire_notifies_display(self):  # pdis-bridge
        order = self._create_pos_order(table=self.table)  # pdis-bridge
        course = self.env['restaurant.order.course'].create({  # pdis-bridge
            'order_id': order.id,
            'name': 'RPD Course 2',
            'index': 2,
            'fired': False,
        })
        self.assertFalse(course.fired)  # pdis-bridge
        self.env['pos.prep.order'].fire_course(order.id, course.id)  # pdis-bridge
        course.invalidate_recordset(['fired', 'fired_date'])  # pdis-bridge
        self.assertTrue(course.fired)  # pdis-bridge
        self.assertTrue(course.fired_date)  # pdis-bridge
        self.env['pos.prep.order']._notify_pdis([order.id])  # pdis-bridge
        self.assertIn(self.display, self.display._get_preparation_displays(order, []))

    def test_a14_table_transfer_refresh_fields(self):  # pdis-bridge
        order = self._create_pos_order(table=self.table)  # pdis-bridge
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        line = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 2,
        })
        self.assertTrue(line)
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        order.write({'table_id': self.second_table.id})  # pdis-bridge
        self.assertEqual(order.table_id, self.second_table)  # pdis-bridge

    def test_a15_split_bill_inherits_stage(self):  # pdis-bridge
        order = self._create_pos_order(table=self.table)  # pdis-bridge
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        source = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
        })
        target = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
        })
        source.write({
            'stage_id': self.stages[1].id,  # pdis-bridge
            'last_stage_id': self.stages[0].id,  # pdis-bridge
            'todo': False,
            'last_stage_change': fields.Datetime.now(),  # pdis-bridge
        })
        self.env['pos.prep.line'].apply_stage_from_source([(source.uuid, target.uuid)])
        target.invalidate_recordset(['stage_id', 'last_stage_id', 'todo'])  # pdis-bridge
        self.assertEqual(target.stage_id, self.stages[1])  # pdis-bridge
        self.assertEqual(target.last_stage_id, self.stages[0])  # pdis-bridge
        self.assertFalse(target.todo)  # pdis-bridge

    def test_a10_rbac_and_multi_company_scope(self):  # pdis-bridge
        company_b = self.env['res.company'].create({'name': 'RPD Company B'})  # pdis-bridge
        pos_user_group = self.env.ref('point_of_sale.group_pos_user')  # pdis-bridge
        pos_manager_group = self.env.ref('point_of_sale.group_pos_manager')  # pdis-bridge
        user = self.env['res.users'].create({  # pdis-bridge
            'name': 'RPD Cashier',
            'login': 'rpd_cashier',
            'company_id': self.company.id,  # pdis-bridge
            'company_ids': [Command.set([self.company.id])],  # pdis-bridge
            'group_ids': [Command.set([pos_user_group.id])],  # pdis-bridge
        })
        manager = self.env['res.users'].create({  # pdis-bridge
            'name': 'RPD Manager',
            'login': 'rpd_manager',
            'company_id': self.company.id,  # pdis-bridge
            'company_ids': [Command.set([self.company.id])],  # pdis-bridge
            'group_ids': [Command.set([pos_manager_group.id])],  # pdis-bridge
        })
        stage_b = self.env['pos.prep.stage'].with_company(company_b).create({'name': 'RPD B Stage'})
        display_b = self.env['pos.prep.display'].with_company(company_b).create({  # pdis-bridge
            'name': 'RPD B Display',
            'company_id': company_b.id,  # pdis-bridge
            'stage_ids': [Command.set(stage_b.ids)],  # pdis-bridge
        })
        visible = self.env['pos.prep.display'].with_user(user).search([])  # pdis-bridge
        self.assertIn(self.display, visible)  # pdis-bridge
        self.assertNotIn(display_b, visible)  # pdis-bridge
        with self.assertRaises(AccessError):  # pdis-bridge
            self.env['pos.prep.display'].with_user(user).create({  # pdis-bridge
                'name': 'RPD Forbidden',
                'company_id': self.company.id,  # pdis-bridge
                'stage_ids': [Command.set(self.stages[0].ids)],  # pdis-bridge
            })
        created = self.env['pos.prep.display'].with_user(manager).create({  # pdis-bridge
            'name': 'RPD Manager Display',  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'stage_ids': [Command.set(self.stages[0].ids)],  # pdis-bridge
        })
        self.assertTrue(created)
        self.assertEqual(self.display.read(['name'])[0]['name'], 'RPD Kitchen Display')

    def test_a16_onboarding_seeds_default_display(self):  # pdis-bridge
        main_config = self.env.ref(  # pdis-bridge
            'pos_restaurant.pos_config_main_restaurant', raise_if_not_found=False  # pdis-bridge
        )
        if not main_config:
            second_cash_journal = self.env['account.journal'].create({  # pdis-bridge
                'name': 'RPD Onboarding Cash Journal',  # pdis-bridge
                'type': 'cash',
                'code': 'RPDOC',
                'company_id': self.company.id,  # pdis-bridge
            })
            second_cash_method = self.env['pos.payment.method'].create({  # pdis-bridge
                'name': 'RPD Onboarding Cash',  # pdis-bridge
                'journal_id': second_cash_journal.id,  # pdis-bridge
                'type': 'cash',
                'company_id': self.company.id,  # pdis-bridge
            })
            main_config = self.env['pos.config'].create({  # pdis-bridge
                'name': 'RPD Onboarding Config',  # pdis-bridge
                'company_id': self.company.id,  # pdis-bridge
                'journal_id': self.sale_journal.id,  # pdis-bridge
                'payment_method_ids': [Command.set(second_cash_method.ids)],  # pdis-bridge
                'module_pos_restaurant': True,  # pdis-bridge
            })
            self.env['ir.model.data']._update_xmlids([{  # pdis-bridge
                'xml_id': 'pos_restaurant.pos_config_main_restaurant',  # pdis-bridge
                'record': main_config,
                'noupdate': True,
            }])
        before = self.env['pos.prep.display'].search([('pos_config_ids', 'in', main_config.ids)])
        self.env['pos.config']._init_preparation_display_data()  # pdis-bridge
        after = self.env['pos.prep.display'].search([('pos_config_ids', 'in', main_config.ids)])
        self.assertTrue(after)
        if before:
            self.assertEqual(len(after), len(before))  # pdis-bridge
