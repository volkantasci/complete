# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityInstall(TransactionCase):
    def test_quality_models_and_app_registered(self):
        for model_name in (
            "quality.alert.team",
            "quality.point",
            "quality.point.test_type",
            "quality.check",
            "quality.alert",
            "quality.alert.stage",
            "quality.reason",
            "quality.tag",
            "quality.check.wizard",
        ):
            self.assertIn(model_name, self.env)
        mod = self.env["ir.module.module"].search([("name", "=", "quality_control")], limit=1)
        self.assertTrue(mod.application)
        self.assertEqual(mod.state, "installed")
