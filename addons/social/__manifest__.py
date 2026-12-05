# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Social Marketing",
    "version": "20.0.1.0.0",
    "category": "Marketing/Social Marketing",
    "sequence": 175,
    "summary": "Monitor social streams, schedule posts, and track campaign engagement",
    "description": (
        "Clean-room Social Marketing application providing a multi-column live Feed dashboard "
        "with account KPIs, interactive comments and media lightbox modals, unified and "
        "split-per-network post composer with live previews, scheduling and live post tracking, "
        "UTM campaign and Link Tracker click attribution, Digest KPIs, and Live Chat social "
        "channel routing."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "digest",
        "iap",
        "im_livechat",
        "link_tracker",
        "mail",
        "web",
    ],
    "data": [
        "security/social_security.xml",
        "security/ir.access.csv",
        "data/social_data.xml",
        "views/social_templates.xml",
        "views/social_media_views.xml",
        "views/social_account_views.xml",
        "views/social_stream_views.xml",
        "views/social_stream_post_views.xml",
        "views/social_post_views.xml",
        "views/social_live_post_views.xml",
        "views/utm_campaign_views.xml",
        "views/digest_views.xml",
        "views/im_livechat_channel_views.xml",
        "views/res_config_settings_views.xml",
        "views/social_menus.xml",
    ],
    "demo": [
        "demo/social_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "social/static/src/scss/social.scss",
            "social/static/src/js/social_formatter.js",
            "social/static/src/js/social_connect_action.js",
            "social/static/src/js/dialogs/media_carousel_dialog.js",
            "social/static/src/js/dialogs/media_carousel_dialog.xml",
            "social/static/src/js/dialogs/add_stream_dialog.js",
            "social/static/src/js/dialogs/add_stream_dialog.xml",
            "social/static/src/js/dialogs/stream_post_comments_dialog.js",
            "social/static/src/js/dialogs/stream_post_comments_dialog.xml",
            "social/static/src/js/fields/social_fields.js",
            "social/static/src/js/fields/social_fields.xml",
            "social/static/src/js/views/stream_post_kanban.js",
            "social/static/src/js/views/stream_post_kanban.xml",
            "social/static/src/js/views/post_kanban.js",
            "social/static/src/js/views/post_kanban.xml",
            "social/static/src/js/views/post_calendar.js",
            "social/static/src/js/views/post_calendar.xml",
        ],
        "mail.assets_public": [
            "social/static/src/js/discuss_social_patch.js",
        ],
        "web.assets_web_dark": [
            "social/static/src/scss/social.dark.scss",
        ],
    },
    "application": True,
    "installable": True,
}
