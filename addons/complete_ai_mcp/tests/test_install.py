# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Install test for complete_ai_mcp."""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteAiMcpInstall(TransactionCase):
    def test_01_install(self):
        for model in (
            "complete.ai.mcp",
            "complete.ai.mcp.model",
            "complete.ai.mcp.token",
            "complete.ai.mcp.log",
        ):
            self.assertIn(model, self.env)
        # The server is disabled by default until configured.
        self.assertFalse(self.env["complete.ai.mcp"].is_enabled())
