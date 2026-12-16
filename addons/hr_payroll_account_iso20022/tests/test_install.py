# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class TestInstall(TransactionCase):
    def test_module_installed(self):
        installed = self.env["ir.module.module"].search(
            [("name", "=", "hr_payroll_account_iso20022")]
        )
        self.assertTrue(installed)
        self.assertEqual(installed.state, "installed")
