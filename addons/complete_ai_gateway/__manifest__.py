# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete AI Gateway",
    "summary": (
        "Connect Odoo Community to a self-hosted odoo-ai-gateway for LLM completions, "
        "OLG chat, embeddings, and document OCR"
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["base_setup", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ai_prompt_data.xml",
        "views/res_config_settings_views.xml",
        "views/ai_gateway_views.xml",
        "views/ai_assistant_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
