# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Knowledge Website",
    "summary": "Publish Knowledge articles publicly with a frameless reader and search integration",
    "description": (
        "Extends Knowledge with web publishing, recursive sub-article publication, "
        "a standalone public reading view with hierarchical navigation and scoped search, "
        "and website-wide search integration."
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/Knowledge",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "knowledge",
        "website",
    ],
    "data": [
        "security/ir.access.csv",
        "views/knowledge_website_views.xml",
        "views/knowledge_public_templates.xml",
    ],
    "assets": {
        "website_knowledge.assets_public_knowledge": [
            ("include", "web.material_symbols_outlined"),
            ("include", "web._assets_helpers"),
            ("include", "web._assets_frontend_helpers"),
            "web/static/src/scss/pre_variables.scss",
            "web/static/lib/bootstrap/scss/_variables.scss",
            "web/static/lib/bootstrap/scss/_variables-dark.scss",
            "web/static/lib/bootstrap/scss/_maps.scss",
            ("include", "web._assets_bootstrap_frontend"),
            "website_knowledge/static/src/scss/public_knowledge.scss",
        ],
        "website_knowledge.assets_knowledge_print": [
            "website_knowledge/static/src/scss/public_knowledge_print.scss",
        ],
        "web.assets_backend": [
            "website_knowledge/static/src/scss/share_popover_patch.scss",
            "website_knowledge/static/src/xml/share_popover_patch.xml",
            "website_knowledge/static/src/js/share_popover_patch.js",
            "website_knowledge/static/src/js/top_window_url.js",
        ],
    },
    "installable": True,
    "auto_install": True,
}
