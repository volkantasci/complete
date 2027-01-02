# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete AI Website",
    "summary": (
        "Fill with AI in the Website SEO dialog: generate meta title, description "
        "and keyword suggestions from page content through the self-hosted Complete AI "
        "Gateway"
    ),
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["complete_ai_gateway", "website"],
    "data": [
        "views/website_page_views.xml",
    ],
    "assets": {
        "website.assets_editor": [
            "complete_ai_website/static/src/js/seo_fill_with_ai_patch.js",
        ],
    },
    "installable": True,
    "application": False,
}
