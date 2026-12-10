# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Studio",
    "summary": "Generate adaptive Website Model Pages and expose any model in Website Form Builder",
    "description": (
        "Connects Studio with Website so designers can scaffold model listing and detail "
        "pages directly from the Studio editor and bind Website Builder forms to concrete "
        "non-transient models."
    ),
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "web_studio",
        "website",
    ],
    "data": [
        "views/website_studio_views.xml",
        "views/website_studio_templates.xml",
    ],
    "assets": {
        "web_studio.studio_assets": [
            "website_studio/static/src/studio/model_page_tab.js",
        ],
        "website.website_builder_assets": [
            "website_studio/static/src/builder/studio_form_option_plugin.xml",
            "website_studio/static/src/builder/studio_form_option_plugin.js",
        ],
    },
    "installable": True,
    "auto_install": True,
}
