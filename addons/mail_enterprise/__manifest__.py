# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Mail Enterprise",
    "summary": "Functional groups with responsibles, generated avatars, and Discuss refinements",
    "version": "20.0.1.0.0",
    "category": "Productivity/Discuss",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mail", "web_mobile"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "security/ir.access.csv",
        "views/res_group_functional_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mail_enterprise/static/src/core/common/message_patch.js",
            "mail_enterprise/static/src/core/common/settings_patch.js",
            "mail_enterprise/static/src/core/web/chat_window_patch.js",
            "mail_enterprise/static/src/fields/many2many_tags_res_group_users.js",
            "mail_enterprise/static/src/scss/form_renderer.scss",
            "mail_enterprise/static/src/scss/core.scss",
        ],
        "mail.assets_public": [
            "mail_enterprise/static/src/core/common/message_patch.js",
        ],
        "im_livechat.assets_embed_core": [
            "mail_enterprise/static/src/core/common/message_patch.js",
        ],
    },
}
