# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Map View",
    "version": "20.0.1.0.0",
    "category": "Hidden/Tools",
    "summary": "Interactive geospatial OpenStreetMap view with routing for Odoo 20 Community",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["web", "base_geolocalize"],
    "data": [],
    "assets": {
        "web.assets_backend": [
            "complete_web_map/static/src/map/map_arch_parser.js",
            "complete_web_map/static/src/map/map_controller.js",
            "complete_web_map/static/src/map/map_controller.xml",
            "complete_web_map/static/src/map/map_controller.scss",
            "complete_web_map/static/src/map/map_view.js",
        ],
    },
    "installable": True,
    "application": False,
}
