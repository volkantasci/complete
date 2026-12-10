# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Import from Peppol",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Route incoming PEPPOL electronic invoices into a configured Documents folder.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["account_peppol", "documents"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
}
