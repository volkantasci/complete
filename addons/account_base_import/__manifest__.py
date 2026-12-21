# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting Import",
    "summary": "Guided accounting import, chart upsert, journal item splitting, and summary",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_accountant", "base_import", "account_asset_management"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "data/actions.xml",
        "views/account_import_summary_views.xml", "views/account_account_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_base_import/static/src/scss/account_base_import.scss",
            "account_base_import/static/src/components/account_import_guide.xml",
            "account_base_import/static/src/components/account_import_guide.js",
            "account_base_import/static/src/import_action/account_import_action.js",
        ],
    },
    "installable": True,
    "application": False,
}
