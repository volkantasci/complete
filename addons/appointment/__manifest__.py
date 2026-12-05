# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appointments",
    "version": "20.0.1.0.0",
    "category": "Services/Appointment",
    "sequence": 10,
    "summary": "Online scheduling, booking pages, staff and resource capacity management",
    "description": (
        "Publish online appointment booking pages, coordinate staff and physical resource "
        "availability, manage capacities and closing days, share short invitation links "
        "from Calendar, and track bookings across Gantt, Calendar, Kanban, List, and Pivot views."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "calendar",
        "digest",
        "phone_validation",
        "portal",
        "resource",
        "rating",
        "web_gantt",
    ],
    "data": [
        "security/appointment_security.xml",
        "security/ir.access.csv",
        "data/appointment_data.xml",
        "views/appointment_slot_views.xml",
        "views/appointment_resource_views.xml",
        "views/appointment_question_views.xml",
        "views/appointment_invite_views.xml",
        "views/appointment_leave_views.xml",
        "views/appointment_type_views.xml",
        "views/calendar_event_views.xml",
        "views/appointment_menus.xml",
        "views/appointment_templates_directory.xml",
        "views/appointment_templates_registration.xml",
        "views/appointment_templates_validation.xml",
        "views/appointment_portal_templates.xml",
    ],
    "demo": [
        "demo/appointment_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "appointment/static/src/scss/appointment.scss",
            "appointment/static/src/views/kanban/**/*",
            "appointment/static/src/views/gantt/**/*",
            "appointment/static/src/views/calendar/**/*",
            "appointment/static/src/components/**/*",
        ],
        "web.assets_web_dark": [
            "appointment/static/src/scss/appointment.dark.scss",
        ],
        "web.assets_frontend": [
            "appointment/static/src/frontend/appointment_frontend.scss",
            "appointment/static/src/frontend/appointment_frontend.js",
        ],
    },
    "installable": True,
    "application": True,
}
