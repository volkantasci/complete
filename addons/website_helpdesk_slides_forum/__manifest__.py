# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Slides Forum Helpdesk",
    "summary": "Hides duplicate eLearning course links on team multi-forum directory screens",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_helpdesk", "website_slides_forum", "website_helpdesk_forum"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "views/forum_directory_override.xml",
    ],
}
