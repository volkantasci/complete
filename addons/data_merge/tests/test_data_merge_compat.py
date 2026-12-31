# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDataMergeCompat(TransactionCase):
    def test_compat_module_installs_with_engine(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("data_recycle", "data_cleaning", "data_merge"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed", f"{name} must be installed")
        # The deduplication engine lives in data_cleaning and remains the only one.
        self.assertIn("data_merge.model", self.env)
        self.assertIn("data_merge.rule", self.env)
        self.assertIn("data_merge.group", self.env)
        self.assertIn("data_merge.record", self.env)
        self.assertTrue(self.env.ref("data_cleaning.action_data_merge_config"))
        self.assertTrue(self.env.ref("data_cleaning.action_data_merge_record"))
        self.assertTrue(self.env.ref("data_cleaning.ir_cron_find_duplicates"))
        # No duplicate root menu: exactly one Data Cleaning root exists.
        roots = self.env["ir.ui.menu"].search(
            [("parent_id", "=", False), ("name", "=", "Data Cleaning"), ("active", "=", True)]
        )
        self.assertEqual(len(roots), 1)
