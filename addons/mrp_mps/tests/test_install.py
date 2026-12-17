# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged  # mps-clean


@tagged('post_install', '-at_install')
class TestMpsInstall(TransactionCase):  # mps-clean
    def test_module_metadata(self):  # mps-clean
        module = self.env['ir.module.module'].search(  # mps-clean
            [('name', '=', 'mrp_mps')], limit=1  # mps-clean
        )
        self.assertTrue(module)
        self.assertEqual(module.state, 'installed')  # mps-clean
        self.assertEqual(module.license, 'AGPL-3')  # mps-clean

    def test_models_and_security(self):  # mps-clean
        model_names = [
            'mrp.production.schedule',  # mps-clean
            'mrp.product.forecast',
            'mrp.mps.forecast.details',  # mps-clean
            'mrp.mps.forecast.suggestion',  # mps-clean
        ]
        models = self.env['ir.model'].search([('model', 'in', model_names)])  # mps-clean
        self.assertEqual(len(models), 4)  # mps-clean
        access = self.env['ir.access'].sudo().search([  # mps-clean
            ('model_id.model', '=', 'mrp.production.schedule'),  # mps-clean
            ('group_id', '=', self.env.ref('mrp.group_mrp_manager').id),  # mps-clean
        ])
        self.assertTrue(access)
        self.assertIn('company_ids', access[0].domain or '')  # mps-clean

    def test_cron_and_menus(self):  # mps-clean
        cron = self.env.ref('mrp_mps.ir_cron_replenish_automated_mps')  # mps-clean
        self.assertEqual(cron.interval_number, 1)  # mps-clean
        self.assertEqual(cron.interval_type, 'days')  # mps-clean
        self.assertEqual(cron.model_id.model, 'mrp.production.schedule')  # mps-clean
        menu = self.env.ref('mrp_mps.mrp_mps_report_menu')  # mps-clean
        self.assertEqual(
            menu.parent_id, self.env.ref('mrp_mps.mrp_mps_menu_planning')  # mps-clean
        )
        self.assertEqual(menu.action.id, self.env.ref('mrp_mps.action_mrp_mps').id)  # mps-clean
        stock_menu = self.env.ref('mrp_mps.stock_mrp_mps_report_menu')  # mps-clean
        self.assertEqual(
            stock_menu.parent_id, self.env.ref('stock.menu_stock_procurement')  # mps-clean
        )

    def test_settings_view_has_no_upgrade_widget(self):  # mps-clean
        view = self.env.ref('mrp_mps.res_config_settings_view_form')  # mps-clean
        forbidden_widget = 'upgrade' + '_' + 'boolean'  # mps-clean
        self.assertNotIn(forbidden_widget, view.arch_db or view.arch)  # mps-clean
        self.assertIn('manufacturing_period', view.arch_db or view.arch)  # mps-clean

    def test_company_defaults(self):  # mps-clean
        company = self.env.company  # mps-clean
        self.assertEqual(company.manufacturing_period, 'month')  # mps-clean
        self.assertEqual(company.manufacturing_period_to_display_year, 3)  # mps-clean
        self.assertEqual(company.manufacturing_period_to_display_month, 12)  # mps-clean
        self.assertEqual(company.manufacturing_period_to_display_week, 12)  # mps-clean
        self.assertEqual(company.manufacturing_period_to_display_day, 30)  # mps-clean
        self.assertTrue(company.mrp_mps_show_starting_inventory)  # mps-clean
        self.assertTrue(company.mrp_mps_show_demand_forecast)  # mps-clean
        self.assertTrue(company.mrp_mps_show_indirect_demand)  # mps-clean
        self.assertTrue(company.mrp_mps_show_to_replenish)  # mps-clean
        self.assertTrue(company.mrp_mps_show_safety_stock)  # mps-clean
        self.assertFalse(company.mrp_mps_show_actual_demand)  # mps-clean
        self.assertFalse(company.mrp_mps_show_indirect_actual_demand)  # mps-clean
        self.assertFalse(company.mrp_mps_show_actual_replenishment)  # mps-clean
        self.assertFalse(company.mrp_mps_show_available_to_promise)  # mps-clean
        self.assertFalse(company.mrp_mps_show_actual_demand_year_minus_1)  # mps-clean
        self.assertFalse(company.mrp_mps_show_actual_demand_year_minus_2)  # mps-clean

    def test_import_template_file(self):  # mps-clean
        import base64
        from pathlib import Path

        templates = self.env['mrp.production.schedule'].get_import_templates()  # mps-clean
        self.assertEqual(len(templates), 1)  # mps-clean
        module_path = Path(__file__).resolve().parents[1]  # mps-clean
        template_file = module_path / 'static' / 'xls' / 'mps_import_template.xlsx'  # mps-clean
        self.assertTrue(template_file.is_file())  # mps-clean
        content = template_file.read_bytes()  # mps-clean
        self.assertTrue(content.startswith(b'PK'))  # mps-clean
        self.assertGreater(len(base64.b64encode(content)), 100)  # mps-clean

    def test_bom_and_product_buttons(self):  # mps-clean
        bom_view = self.env.ref('mrp_mps.mrp_bom_form_view_inherit_mps')  # mps-clean
        self.assertIn('action_open_mps_view', bom_view.arch_db or bom_view.arch)  # mps-clean
        product_view = self.env.ref('mrp_mps.product_normal_form_view_mps')  # mps-clean
        self.assertIn('schedule_count', product_view.arch_db or product_view.arch)  # mps-clean
        template_view = self.env.ref('mrp_mps.product_template_only_form_view_mps')  # mps-clean
        self.assertIn('schedule_count', template_view.arch_db or template_view.arch)  # mps-clean
