# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosSettleDueInstall(TransactionCase):

    def test_manifest_and_due_list_view(self):
        module = self.env['ir.module.module'].search([('name', '=', 'pos_settle_due')], limit=1)
        self.assertTrue(module)
        self.assertEqual(module.state, 'installed')
        manifest = get_manifest('pos_settle_due')
        self.assertEqual(manifest['version'], '20.0.1.0.0')
        self.assertEqual(manifest['license'], 'AGPL-3')
        self.assertEqual(manifest['author'], 'Complete contributors')
        self.assertTrue(manifest.get('auto_install'))
        self.assertFalse(manifest.get('application'))
        self.assertEqual(manifest['depends'], ['point_of_sale'])
        view = self.env.ref('pos_settle_due.due_account_move_list_view')
        self.assertEqual(view.model, 'account.move')
        self.assertEqual(view.type, 'list')
        arch = view.arch
        for expected in (
            'name="currency_id" column_invisible="1"',
            'name="name"',
            'name="invoice_date"',
            'name="invoice_date_due" widget="relative_date"',
            'name="amount_total" sum="Total"',
            'string="Due" sum="Total Due"',
            'widget="badge"',
        ):
            self.assertIn(expected, arch)
        rendered = self.env['account.move'].get_view(view.id, 'list')
        self.assertIn('relative_date', rendered['arch'])
        self.assertIn('payment_state', rendered['arch'])