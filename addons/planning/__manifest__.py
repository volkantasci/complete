# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Planning",
    "summary": "Schedule employee and material shifts, roles, open shifts, and capacity",
    "version": "20.0.1.0.0",
    "category": "Services/Project",
    "sequence": 130,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/planning.png",
    "depends": [
        "web_gantt",
        "hr",
        "resource",
        "resource_mail",
        "mail",
        "digest",
    ],
    "data": [
        "security/planning_security.xml",
        "security/ir.access.csv",
        "data/planning_data.xml",
        "data/mail_templates.xml",
        "report/planning_report.xml",
        "views/planning_role_views.xml",
        "views/planning_template_views.xml",
        "views/planning_resource_views.xml",
        "views/planning_slot_views.xml",
        "views/planning_analysis_views.xml",
        "views/planning_send_views.xml",
        "views/planning_config_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "planning/static/src/scss/planning.scss",
            "planning/static/src/core/planning_resource_model.js",
            "planning/static/src/core/avatar_card_roles_patch.xml",
            "planning/static/src/core/avatar_card_roles_patch.js",
            "planning/static/src/dialogs/recurrence_scope_dialog.xml",
            "planning/static/src/dialogs/recurrence_scope_dialog.js",
            "planning/static/src/views/fields/planning_fields.xml",
            "planning/static/src/views/fields/planning_fields.js",
            "planning/static/src/views/planning_gantt/planning_gantt.xml",
            "planning/static/src/views/planning_gantt/planning_gantt.js",
            "planning/static/src/views/planning_calendar/planning_calendar.xml",
            "planning/static/src/views/planning_calendar/planning_calendar.js",
            "planning/static/src/views/planning_views/planning_views.js",
        ],
        "web.assets_web_dark": [
            "planning/static/src/scss/planning_dark.scss",
        ],
        "web.assets_backend_lazy": [
            "planning/static/src/views/planning_analysis/planning_analysis_views.js",
        ],
        "im_livechat.assets_embed_core": [
            "planning/static/src/core/planning_resource_model.js",
        ],
        "mail.assets_public": [
            "planning/static/src/core/planning_resource_model.js",
        ],
        "portal.assets_chatter_helpers": [
            "planning/static/src/core/planning_resource_model.js",
        ],
    },
    "installable": True,
    "application": True,
}
