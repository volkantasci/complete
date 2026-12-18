# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosEnterpriseInstall(TransactionCase):
    def test_a1_module_installed(self):
        module = self.env.ref('base.module_pos_enterprise')
        self.assertEqual(module.state, 'installed')
        self.assertTrue(module.auto_install)
        self.assertFalse(module.application)

    def test_a1_menus_and_actions(self):
        action = self.env.ref('pos_enterprise.action_preparation_display')
        self.assertEqual(action.res_model, 'pos.prep.display')
        menu = self.env.ref('pos_enterprise.menu_pos_preparation_display')
        self.assertTrue(menu.action)
        kitchen = self.env.ref('pos_enterprise.menu_point_kitchen_display_root')
        bridge = self.env['ir.module.module'].search([
            ('name', '=', 'pos_restaurant_preparation_display'),
        ])
        if bridge and bridge.state == 'installed':
            self.assertTrue(kitchen.active)
        else:
            self.assertFalse(kitchen.active)
        self.assertTrue(self.env.ref('pos_enterprise.action_preparation_display_bar_restaurant_filter'))
        self.assertTrue(self.env.ref('pos_enterprise.menu_pos_prep_stage'))
        self.assertTrue(self.env.ref('pos_enterprise.menu_report_preparation_time'))
        self.assertTrue(self.env.ref('pos_enterprise.preparation_display_delete_cron'))

    def test_a1_default_stages_seeded(self):
        for xmlid in (
            'pos_enterprise.stage_to_prepare',
            'pos_enterprise.stage_preparing',
            'pos_enterprise.stage_ready',
            'pos_enterprise.stage_completed',
        ):
            self.assertTrue(self.env.ref(xmlid))

    def test_a1_load_preparation_models(self):
        models = self.env['pos.prep.display']._load_preparation_data_models()
        for model in (
            'pos.prep.display', 'pos.prep.stage', 'pos.prep.order', 'pos.prep.line',
            'pos.order', 'pos.order.line', 'pos.config', 'pos.printer',
            'pos.category', 'pos.preset', 'product.product', 'product.attribute',
            'res.users', 'decimal.precision', 'ir.ui.view',
        ):
            self.assertIn(model, models)

    def test_a1_assets_registered(self):
        from odoo.modules.module import get_manifest

        manifest = get_manifest('pos_enterprise')
        assets = manifest['assets']
        self.assertIn('pos_preparation_display.assets', assets)
        self.assertIn('pos_preparation_display.assets_dark', assets)
        self.assertIn('point_of_sale.assets_pos_dark_styles', assets)
        self.assertIn('point_of_sale.assets_prod_dark', assets)
        self.assertIn('point_of_sale._assets_pos', assets)
        self.assertIn('web.assets_backend', assets)