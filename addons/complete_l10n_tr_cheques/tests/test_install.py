# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestInstall(TransactionCase):
    def test_module_installed(self):
        module = self.env['ir.module.module'].search([('name', '=', 'complete_l10n_tr_cheques')])
        self.assertEqual(module.state, 'installed')

    def test_settings_block_inside_the_invoicing_app(self):
        arch = self.env['res.config.settings'].get_views([(False, 'form')])['views']['form']['arch']
        block = etree.fromstring(arch).xpath("//block[@id='tr_cheques_settings']")
        self.assertEqual(len(block), 1)
        apps = block[0].xpath('ancestor::app')
        self.assertEqual([app.get('name') for app in apps], ['account'])

    def test_view_icons_are_not_font_awesome(self):
        """Odoo 20.0 names the icons of buttons (``icon="menu"``), not ``fa-`` or ``oi-``."""
        views = self.env['ir.ui.view'].search([('model_data_id.module', '=',
                                                'complete_l10n_tr_cheques')])
        self.assertTrue(views)
        for view in views:
            for node in etree.fromstring(view.arch_db).xpath('//*[@icon]'):
                self.assertFalse(node.get('icon').startswith(('fa-', 'oi-')),
                                 f"{view.xml_id}: icon={node.get('icon')}")
