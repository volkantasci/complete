# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Product",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Centralize product template and variant files with product search filters.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "product"],
    "data": [
        "data/documents_product_data.xml",
        "views/documents_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
}
