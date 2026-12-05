# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Phone",
    "version": "20.0.1.0.0",
    "category": "Productivity/Discuss",
    "sequence": 261,
    "summary": "Browser softphone, click-to-call, call queue, recording debrief, and SIP providers",
    "description": (
        "Place, receive, hold, mute, record, transfer, and log voice calls directly inside the "
        "web client through a floating bottom-left softphone with Recent Calls, T9 Keypad dialer, "
        "scheduled Call Activities queue, Demo Mode simulator, SIP/WebSocket providers, "
        "Call Debrief recording playback, and call analytics."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "base",
        "base_setup",
        "bus",
        "mail",
        "phone_validation",
        "resource",
        "web",
    ],
    "data": [
        "security/voip_security.xml",
        "security/ir.access.csv",
        "data/voip_data.xml",
        "views/voip_provider_views.xml",
        "views/voip_call_views.xml",
        "views/mail_activity_schedule_views.xml",
        "views/res_users_views.xml",
        "views/res_config_settings_views.xml",
        "views/voip_menus.xml",
    ],
    "demo": [
        "demo/voip_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "voip/static/src/scss/voip.scss",
            "voip/static/src/core/**/*",
            "voip/static/src/softphone/**/*",
            "voip/static/src/views/**/*",
        ],
        "web.assets_web_dark": [
            "voip/static/src/scss/voip.dark.scss",
        ],
        "voip.assets_sip_demo": [
            "voip/static/src/sip/demo_user_agent.js",
        ],
        "voip.assets_sip_prod": [
            "voip/static/src/sip/prod_user_agent.js",
        ],
    },
    "installable": True,
    "application": True,
}
