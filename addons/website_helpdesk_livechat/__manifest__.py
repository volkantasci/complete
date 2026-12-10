# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website IM Livechat Helpdesk",
    "summary": "Live Chat channels, Discuss ticket commands, and Helpdesk chatbot step",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website_helpdesk", "website_livechat"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "post_init_hook": "_init_helpdesk_livechat_bridge",
    "data": [
        "security/livechat_security.xml",
        "security/ir.access.csv",
        "data/chatbot_helpdesk_data.xml",
        "views/livechat_helpdesk_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "website_helpdesk_livechat/static/src/core/common/helpdesk_ticket_model.js",
            "website_helpdesk_livechat/static/src/core/common/message_patch.js",
            "website_helpdesk_livechat/static/src/core/common/partner_patch.js",
            "website_helpdesk_livechat/static/src/core/common/store_patch.js",
            "website_helpdesk_livechat/static/src/core/web/channel_commands.js",
            "website_helpdesk_livechat/static/src/core/web/livechat_info_list_patch.xml",
            "website_helpdesk_livechat/static/src/core/web/thread_actions.js",
        ],
        "mail.assets_public": [
            "website_helpdesk_livechat/static/src/core/common/helpdesk_ticket_model.js",
            "website_helpdesk_livechat/static/src/core/common/message_patch.js",
            "website_helpdesk_livechat/static/src/core/common/partner_patch.js",
            "website_helpdesk_livechat/static/src/core/common/store_patch.js",
        ],
        "portal.assets_chatter_helpers": [
            "website_helpdesk_livechat/static/src/core/common/helpdesk_ticket_model.js",
            "website_helpdesk_livechat/static/src/core/common/message_patch.js",
            "website_helpdesk_livechat/static/src/core/common/partner_patch.js",
            "website_helpdesk_livechat/static/src/core/common/store_patch.js",
        ],
    },
}
