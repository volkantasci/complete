# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDatabasesAuthInstall(TransactionCase):
    def test_module_installed(self):
        module = self.env['ir.module.module'].search([('name', '=', 'databases_auth')])
        self.assertEqual(module.state, 'installed')
