# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMrpPlmApp(TransactionCase):
    """Verify mrp_plm installs cleanly as an AGPL-3 clean-room application."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "mrp_plm")], limit=1
        )
        self.assertTrue(module, "Module record mrp_plm must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_core_models_security_and_seed_data_present(self):
        expected_models = [
            "mrp.eco",
            "mrp.eco.type",
            "mrp.eco.stage",
            "mrp.eco.approval.template",
            "mrp.eco.approval",
            "mrp.eco.bom.change",
            "mrp.eco.routing.change",
            "mrp.eco.tag",
            "mrp.eco.update.product.version",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)

        self.assertTrue(self.env.ref("mrp_plm.res_groups_privilege_plm"))
        self.assertTrue(self.env.ref("mrp_plm.group_plm_user"))
        self.assertTrue(self.env.ref("mrp_plm.group_plm_manager"))
        self.assertTrue(self.env.ref("mrp_plm.ecotype_product_revision"))
        self.assertTrue(self.env.ref("mrp_plm.ecotype_new_product_introduction"))
        self.assertTrue(self.env.ref("mrp_plm.ecostage_bom_update_new"))
        self.assertTrue(self.env.ref("mrp_plm.ecostage_bom_update_progress"))
        self.assertTrue(self.env.ref("mrp_plm.ecostage_bom_update_validated"))
        self.assertTrue(self.env.ref("mrp_plm.ecostage_bom_update_effective"))
        self.assertTrue(self.env.ref("mrp_plm.seq_eco"))
        self.assertTrue(self.env.ref("mrp_plm.action_mrp_eco_report"))
        self.assertTrue(self.env.ref("mrp_plm.action_production_order_create_eco"))

        # Ensure legacy complete_plm menu does not duplicate the PLM app icon if co-installed
        legacy_menu = self.env.ref(
            "complete_plm.menu_complete_plm_root", raise_if_not_found=False
        )
        if legacy_menu:
            self.assertFalse(legacy_menu.active)
