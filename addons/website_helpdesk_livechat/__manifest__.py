# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website IM Livechat Helpdesk",
    "summary": "Live Chat channels, Discuss ticket commands, and Helpdesk chatbot step",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_helpdesk", "website_livechat"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "post_init_hook": "_create_livechat_channel",
    "data": [
        "security/livechat_security.xml",
        "security/ir.access.csv",
        "data/chatbot_helpdesk_data.xml",
        "views/livechat_helpdesk_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "website_helpdesk_livechat/static/src/core/common/**/*",
            "website_helpdesk_livechat/static/src/core/web/**/*",
        ],
        "mail.assets_public": [
            "website_helpdesk_livechat/static/src/core/common/**/*",
        ],
        "portal.assets_chatter_helpers": [
            "website_helpdesk_livechat/static/src/core/common/**/*",
        ],
    },
}
