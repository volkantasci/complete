# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Event Social",
    "version": "20.0.1.0.0",
    "category": "Marketing/Social",
    "summary": "Schedule automated social post templates from Event communications.",
    "description": (
        "Connects Events communication schedulers and event templates with Social Marketing "
        "post templates, enforcing event-based triggers, skipping accountless templates, "
        "cascading cleanup on template deletion, and tagging rows with a thumbs-up symbol."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["event", "social"],
    "data": [
        "security/ir.access.csv",
    ],
    "assets": {
        "web.assets_backend": [
            "event_social/static/src/template_reference_field/event_social_template_icon.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
}
