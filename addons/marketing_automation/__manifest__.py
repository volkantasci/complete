# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Marketing Automation",
    "summary": (
        "Build automated branching email and action journeys with a visual "
        "horizontal flow editor, multi-mode enrollment, webhooks, and trace analytics"
    ),
    "version": "20.0.1.0.0",
    "category": "Marketing/Marketing Automation",
    "sequence": 195,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/marketing_automation.png",
    "depends": [
        "mass_mailing",
        "resource",
    ],
    "data": [
        "security/marketing_automation_security.xml",
        "security/ir.access.csv",
        "data/marketing_automation_cron.xml",
        "views/mailing_extensions_views.xml",
        "views/marketing_campaign_test_views.xml",
        "views/marketing_campaign_views.xml",
        "views/marketing_activity_views.xml",
        "views/marketing_participant_views.xml",
        "views/marketing_trace_views.xml",
        "views/marketing_automation_menus.xml",
    ],
    "demo": [
        "demo/marketing_automation_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "marketing_automation/static/src/scss/marketing_automation.scss",
            "marketing_automation/static/src/xml/marketing_automation_templates.xml",
            "marketing_automation/static/src/js/flow_layout.js",
            "marketing_automation/static/src/js/campaign_template_dialog.js",
            "marketing_automation/static/src/js/add_step_popover.js",
            "marketing_automation/static/src/js/campaign_flow_view.js",
            "marketing_automation/static/src/js/participant_trace_flow_view.js",
            "marketing_automation/static/src/js/cross_app_enrollment.js",
        ],
        "web.assets_web_dark": [
            "marketing_automation/static/src/scss/marketing_automation.dark.scss",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": True,
}
