# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Frontdesk",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Frontdesk",
    "sequence": 231,
    "summary": "Reception kiosk, visitor check-in, host alerts, and printable badges",
    "description": (
        "Clean-room Reception Frontdesk application providing station management, "
        "visitor check-in and auto-checkout tracking, host arrival notifications, "
        "printable PDF visitor badges, and a standalone public kiosk with mobile QR self check-in."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "hr",
        "web_gantt",
    ],
    "data": [
        "security/frontdesk_security.xml",
        "security/ir.access.csv",
        "data/frontdesk_data.xml",
        "report/frontdesk_visitor_badge.xml",
        "views/frontdesk_frontdesk_views.xml",
        "views/frontdesk_visitor_views.xml",
        "views/frontdesk_menus.xml",
        "views/frontdesk_kiosk_templates.xml",
    ],
    "demo": [
        "demo/frontdesk_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "frontdesk/static/src/scss/frontdesk_backend.scss",
        ],
        "frontdesk.assets_frontdesk": [
            ("include", "web._assets_helpers"),
            ("include", "web._assets_primary_variables"),
            ("include", "web._assets_frontend_helpers"),
            "web/static/src/scss/pre_variables.scss",
            "web/static/lib/bootstrap/scss/_variables.scss",
            "web/static/lib/bootstrap/scss/_variables-dark.scss",
            "web/static/lib/bootstrap/scss/_maps.scss",
            ("include", "web._assets_bootstrap_frontend"),
            ("include", "web._assets_bootstrap_backend"),
            "/web/static/lib/bootstrap/scss/_functions.scss",
            "/web/static/lib/bootstrap/scss/_mixins.scss",
            "/web/static/lib/bootstrap/scss/utilities/_api.scss",
            ("include", "web.icons_fonts"),
            ("include", "web._assets_core"),
            "web/static/src/session.js",
            "frontdesk/static/src/kiosk/**/*",
        ],
    },
    "application": True,
    "installable": True,
}
