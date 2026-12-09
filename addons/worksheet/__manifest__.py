# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Worksheets",
    "summary": "Reusable property-based worksheet templates and printable summaries",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["web"],
    "data": [
        "security/ir.access.csv",
        "views/worksheet_template_views.xml",
        "views/worksheet_template_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "worksheet/static/src/components/worksheet_properties_definition_field.scss",
            "worksheet/static/src/components/worksheet_properties_definition_field.js",
            "worksheet/static/src/components/worksheet_properties_definition_field.xml",
            "worksheet/static/src/components/worksheet_properties_field.js",
            "worksheet/static/src/components/worksheet_properties_field.xml",
            "worksheet/static/src/views/worksheet_template_views.js",
        ],
        "web.assets_web_dark": [
            "worksheet/static/src/components/worksheet_properties_definition_field.dark.scss",
        ],
        "web.assets_frontend": [
            "worksheet/static/src/scss/worksheet_portal.scss",
        ],
        "web.report_assets_common": [
            "worksheet/static/src/scss/worksheet_portal.scss",
        ],
    },
    "installable": True,
    "application": False,
}
