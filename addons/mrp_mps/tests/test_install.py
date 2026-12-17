# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMpsInstall(TransactionCase):
    def test_module_metadata(self):
        module = self.env['ir.module.module'].search(
            [('name', '=', 'mrp_mps')], limit=1
        )
        self.assertTrue(module)
        self.assertEqual(module.state, 'installed')
        self.assertEqual(module.license, 'AGPL-3')

    def test_models_and_security(self):
        model_names = [
            'mrp.production.schedule',
            'mrp.product.forecast',
            'mrp.mps.forecast.details',
            'mrp.mps.forecast.suggestion',
        ]
        models = self.env['ir.model'].search([('model', 'in', model_names)])
        self.assertEqual(len(models), 4)
        access = self.env['ir.access'].sudo().search([
            ('model_id.model', '=', 'mrp.production.schedule'),
            ('group_id', '=', self.env.ref('mrp.group_mrp_manager').id),
        ])
        self.assertTrue(access)
        self.assertIn('company_ids', access[0].domain or '')

    def test_cron_and_menus(self):
        cron = self.env.ref('mrp_mps.ir_cron_replenish_automated_mps')
        self.assertEqual(cron.interval_number, 1)
        self.assertEqual(cron.interval_type, 'days')
        self.assertEqual(cron.model_id.model, 'mrp.production.schedule')
        menu = self.env.ref('mrp_mps.mrp_mps_report_menu')
        self.assertEqual(
            menu.parent_id, self.env.ref('mrp_mps.mrp_mps_menu_planning')
        )
        self.assertEqual(menu.action.id, self.env.ref('mrp_mps.action_mrp_mps').id)
        stock_menu = self.env.ref('mrp_mps.stock_mrp_mps_report_menu')
        self.assertEqual(
            stock_menu.parent_id, self.env.ref('stock.menu_stock_procurement')
        )

    def test_settings_view_has_no_upgrade_widget(self):
        view = self.env.ref('mrp_mps.res_config_settings_view_form')
        forbidden_widget = 'upgrade' + '_' + 'boolean'
        self.assertNotIn(forbidden_widget, view.arch_db or view.arch)
        self.assertIn('manufacturing_period', view.arch_db or view.arch)

    def test_company_defaults(self):
        company = self.env.company
        self.assertEqual(company.manufacturing_period, 'month')
        self.assertEqual(company.manufacturing_period_to_display_year, 3)
        self.assertEqual(company.manufacturing_period_to_display_month, 12)
        self.assertEqual(company.manufacturing_period_to_display_week, 12)
        self.assertEqual(company.manufacturing_period_to_display_day, 30)
        self.assertTrue(company.mrp_mps_show_starting_inventory)
        self.assertTrue(company.mrp_mps_show_demand_forecast)
        self.assertTrue(company.mrp_mps_show_indirect_demand)
        self.assertTrue(company.mrp_mps_show_to_replenish)
        self.assertTrue(company.mrp_mps_show_safety_stock)
        self.assertFalse(company.mrp_mps_show_actual_demand)
        self.assertFalse(company.mrp_mps_show_indirect_actual_demand)
        self.assertFalse(company.mrp_mps_show_actual_replenishment)
        self.assertFalse(company.mrp_mps_show_available_to_promise)
        self.assertFalse(company.mrp_mps_show_actual_demand_year_minus_1)
        self.assertFalse(company.mrp_mps_show_actual_demand_year_minus_2)

    def test_import_template_file(self):
        import base64
        from pathlib import Path

        templates = self.env['mrp.production.schedule'].get_import_templates()
        self.assertEqual(len(templates), 1)
        module_path = Path(__file__).resolve().parents[1]
        template_file = module_path / 'static' / 'xls' / 'mps_import_template.xlsx'
        self.assertTrue(template_file.is_file())
        content = template_file.read_bytes()
        self.assertTrue(content.startswith(b'PK'))
        self.assertGreater(len(base64.b64encode(content)), 100)

    def test_bom_and_product_buttons(self):
        bom_view = self.env.ref('mrp_mps.mrp_bom_form_view_inherit_mps')
        self.assertIn('action_open_mps_view', bom_view.arch_db or bom_view.arch)
        product_view = self.env.ref('mrp_mps.product_normal_form_view_mps')
        self.assertIn('schedule_count', product_view.arch_db or product_view.arch)
        template_view = self.env.ref('mrp_mps.product_template_only_form_view_mps')
        self.assertIn('schedule_count', template_view.arch_db or template_view.arch)