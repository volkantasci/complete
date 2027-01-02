# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete AI Fields",
    "summary": (
        "Generate or suggest record field values from record context and a prompt "
        "through the self-hosted Complete AI Gateway (no IAP credits)"
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/AI",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["base_setup", "mail", "complete_ai_gateway"],
    "data": [
        "security/ai_fields_security.xml",
        "security/ir.access.csv",
        "data/ai_field_data.xml",
        "views/complete_ai_field_views.xml",
        "views/complete_ai_field_batch_views.xml",
        "views/complete_ai_field_log_views.xml",
        "views/complete_ai_field_run_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": False,
}
