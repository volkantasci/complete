# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "SAF-T Import",
    "summary": "Import accounting history, master data, and opening balances from SAF-T XML files",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_saft", "account_base_import"],
    "data": [
        "security/ir.access.csv",
        "views/account_saft_import_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_saft_import/static/src/xml/saft_import_template.xml",
            "account_saft_import/static/src/js/account_import_guide_patch.js",
        ],
    },
    "installable": True,
    "application": False,
}
