# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class TestInstall(TransactionCase):
    def test_module_installed(self):
        installed = self.env['ir.module.module'].search([
            ('name', '=', 'complete_purchase_accountant'),
        ])
        self.assertEqual(len(installed), 1)
        self.assertEqual(installed[0].state, 'installed')
