# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Fleet",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Centralize Fleet vehicle files and link uploaded documents straight to vehicles.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "fleet"],
    "data": [
        "data/documents_fleet_data.xml",
        "views/fleet_vehicle_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_fleet_post_init",
}
