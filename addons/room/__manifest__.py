# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Meeting Rooms",
    "version": "20.0.1.0.0",
    "category": "Productivity/Room",
    "sequence": 6,
    "summary": "Manage meeting rooms, prevent booking overlaps, and run wall-mounted room displays",
    "description": (
        "Clean-room Meeting Rooms application providing office and room directories with "
        "custom dynamic properties, non-overlapping booking timelines (Gantt, Calendar, "
        "List, Kanban, Form), and a standalone public tablet kiosk synchronized live over "
        "the messaging bus."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "mail",
        "web_gantt",
    ],
    "data": [
        "security/room_security.xml",
        "security/ir.access.csv",
        "views/room_office_views.xml",
        "views/room_room_views.xml",
        "views/room_booking_views.xml",
        "views/room_menus.xml",
        "views/room_kiosk_templates.xml",
    ],
    "demo": [
        "demo/room_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "room/static/src/views/room_booking_gantt.js",
            "room/static/src/views/room_kanban_status.js",
            "room/static/src/views/room_kanban_status.xml",
            "room/static/src/scss/room_backend.scss",
        ],
        "room.assets_room_booking": [
            ("include", "web._assets_helpers"),
            ("include", "web._assets_primary_variables"),
            ("include", "web._assets_frontend_helpers"),
            "web/static/src/scss/pre_variables.scss",
            "web/static/lib/bootstrap/scss/_variables.scss",
            "web/static/lib/bootstrap/scss/_variables-dark.scss",
            "web/static/lib/bootstrap/scss/_maps.scss",
            ("include", "web._assets_bootstrap_frontend"),
            "/web/static/lib/bootstrap/scss/_functions.scss",
            "/web/static/lib/bootstrap/scss/_mixins.scss",
            "/web/static/lib/bootstrap/scss/utilities/_api.scss",
            ("include", "web.icons_fonts"),
            ("include", "web._assets_core"),
            "web/static/src/session.js",
            "bus/static/src/*.js",
            "bus/static/src/services/**/*.js",
            ("remove", "bus/static/src/services/assets_watchdog_plugin.js"),
            ("remove", "bus/static/src/simple_notification_plugin.js"),
            "bus/static/src/workers/*",
            ("remove", "bus/static/src/workers/bus_worker_script.js"),
            "room/static/src/room_booking/**/*",
        ],
    },
    "application": True,
    "installable": True,
}
