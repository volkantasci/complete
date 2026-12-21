# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Social Push Notifications",
    "version": "20.0.1.0.0",
    "category": "Marketing/" "Social Marketing",
    "sequence": 176,
    "summary": "Standards-based browser Web Push notifications for website visitors",
    "description": (
        "Clean-room Web Push notifications using local VAPID keys and the standard "
        "RFC 8291/8292 push protocol. Configures website opt-in prompts, serves the "
        "Service Worker and public subscription endpoints, extends Social Posts with "
        "a push composer and desktop preview, and dispatches batched notifications "
        "through the scheduled publishing cron."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "social",
        "website",
    ],
    "data": [
        "security/ir.access.csv",
        "data/social_push_notifications_data.xml",
        "views/res_config_settings_views.xml",
        "views/social_post_views.xml",
        "views/utm_campaign_views.xml",
        "views/website_visitor_views.xml",
        "views/website_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "social_push_notifications/static/src/scss/social_push.scss",
            "social_push_notifications/static/src/js/push_notification_request.js",
            "social_push_notifications/static/src/js/widgets/push_notification_preview.js",
            "social_push_notifications/static/src/js/fields/push_visitor_domain.js",
            "social_push_notifications/static/src/xml/push_notification_request.xml",
            "social_push_notifications/static/src/xml/push_notification_preview.xml",
            "social_push_notifications/static/src/xml/push_visitor_domain.xml",
        ],
        "web.assets_frontend": [
            "social_push_notifications/static/src/scss/push_frontend.scss",
            "social_push_notifications/static/src/xml/push_notification_request.xml",
            "social_push_notifications/static/src/js/push_notification_request.js",
            "social_push_notifications/static/src/js/push_notification_request_interaction.js",
        ],
        "social_push_notifications.assets_push_notifications": [
            "social_push_notifications/static/src/scss/push_frontend.scss",
            "social_push_notifications/static/src/js/push_notification_request.js",
            "social_push_notifications/static/src/js/push_notification_request_interaction.js",
            "social_push_notifications/static/src/xml/push_notification_request.xml",
        ],
    },
    "post_init_hook": "post_init_hook",
    "auto_install": True,
    "application": False,
    "installable": True,
}
