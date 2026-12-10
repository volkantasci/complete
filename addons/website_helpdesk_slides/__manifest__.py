# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Slides Helpdesk",
    "summary": "Surfaces published eLearning courses and lessons inside the Help Center",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_helpdesk", "website_slides"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "views/slides_helpdesk_views.xml",
        "views/slides_helpdesk_templates.xml",
    ],
}
