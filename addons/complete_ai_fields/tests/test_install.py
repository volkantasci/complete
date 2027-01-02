# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Install test for complete_ai_fields."""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteAiFieldsInstall(TransactionCase):
    def test_01_install(self):
        for model in (
            "complete.ai.field",
            "complete.ai.field.log",
            "complete.ai.field.run",
            "complete.ai.field.wizard",
        ):
            self.assertIn(model, self.env)
        self.assertIn("complete.ai.gateway", self.env)
        cron = self.env.ref(
            "complete_ai_fields.ir_cron_compute_ai_fields", raise_if_not_found=False
        )
        self.assertTrue(cron)
        self.assertTrue(cron.active)
