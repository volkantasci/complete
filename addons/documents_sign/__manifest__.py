# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Signatures",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Launch Sign from Documents PDFs, import from Sign, and archive signed copies.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "sign"],
    "data": [
        "security/ir.access.csv",
        "data/documents_sign_data.xml",
        "views/sign_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "documents_sign/static/src/js/document_import_cog_menu.js",
            "documents_sign/static/src/xml/document_import_cog_menu.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_post_init_hook",
}
