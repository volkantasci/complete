# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "WhatsApp",
    "version": "20.0.1.0.0",
    "category": "Productivity/WhatsApp",
    "sequence": 260,
    "summary": "WhatsApp Business templates, interactive chats, composer, and Discuss integration",
    "description": (
        "Clean-room WhatsApp Business messaging application supporting direct Meta Cloud API "
        "and built-in offline Sandbox mode, dynamic message templates with live previews, "
        "interactive messages, batch composer, HMAC webhook processing, blocklists, and "
        "Discuss & Chatter integration."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "mail",
        "phone_validation",
        "utm",
    ],
    "data": [
        "security/whatsapp_security.xml",
        "security/ir.access.csv",
        "data/whatsapp_data.xml",
        "views/whatsapp_preview_templates.xml",
        "views/whatsapp_account_views.xml",
        "views/whatsapp_template_views.xml",
        "views/whatsapp_interactive_views.xml",
        "views/whatsapp_message_views.xml",
        "views/whatsapp_blocklist_views.xml",
        "views/whatsapp_composer_views.xml",
        "views/whatsapp_extensions_views.xml",
        "views/whatsapp_menus.xml",
    ],
    "demo": [
        "demo/whatsapp_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "whatsapp/static/src/scss/whatsapp.scss",
            "whatsapp/static/src/js/whatsapp_widgets.js",
            "whatsapp/static/src/js/whatsapp_widgets.xml",
            "whatsapp/static/src/js/phone_field_patch.js",
            "whatsapp/static/src/js/chatter_whatsapp_patch.js",
            "whatsapp/static/src/js/chatter_whatsapp_patch.xml",
            "whatsapp/static/src/js/discuss_whatsapp_patch.js",
            "whatsapp/static/src/js/discuss_whatsapp_patch.xml",
        ],
        "web.assets_web_dark": [
            "whatsapp/static/src/scss/whatsapp.dark.scss",
        ],
    },
    "application": True,
    "installable": True,
}
