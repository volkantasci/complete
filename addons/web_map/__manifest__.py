# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Map View",
    "summary": "Interactive geospatial map view framework with OpenStreetMap and optional routing",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["web_enterprise", "base_geolocalize"],
    "auto_install": True,
    "installable": True,
    "data": [
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend_lazy": [
            "web_map/static/src/**/*",
            ("remove", "web_map/static/src/**/*.dark.scss"),
        ],
        "web.assets_backend_lazy_dark": [
            "web_map/static/src/**/*.dark.scss",
        ],
    },
}
