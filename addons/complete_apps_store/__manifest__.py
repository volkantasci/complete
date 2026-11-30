# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Apps Store & Settings Bridge",
    "summary": "Removes Enterprise upsells from Apps and Settings and bridges Complete settings",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "base",
        "web",
        "web_enterprise",
    ],
    "auto_install": True,
    "data": [
        "views/ir_module_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "complete_apps_store/static/src/js/complete_settings_patch.js",
        ],
    },
    "installable": True,
    "application": False,
}
