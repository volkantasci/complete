# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Product Lifecycle Management (PLM)",
    "summary": "Engineering change orders, BoM revisions, approvals, and version control",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Product Lifecycle Management (PLM)",
    "sequence": 155,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/mrp_plm.png",
    "depends": [
        "mrp",
    ],
    "data": [
        "security/mrp_plm_security.xml",
        "security/ir.access.csv",
        "data/mrp_data.xml",
        "report/eco_changes_templates.xml",
        "report/mrp_bom_overview_templates.xml",
        "views/mrp_eco_views.xml",
        "views/mrp_bom_views.xml",
        "views/mrp_production_views.xml",
        "views/product_views.xml",
        "views/product_document_views.xml",
        "wizard/mrp_eco_update_product_version_views.xml",
        "views/mrp_plm_menus.xml",
    ],
    "demo": [
        "demo/mrp_plm_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_plm/static/src/scss/mrp_plm.scss",
            "mrp_plm/static/src/scss/mrp_plm_report.scss",
            "mrp_plm/static/src/js/plm_upd_qty.js",
            "mrp_plm/static/src/js/bom_overview_plm.js",
            "mrp_plm/static/src/xml/bom_overview_plm.xml",
            "mrp_plm/static/src/xml/product_document_buttons_plm.xml",
        ],
        "web.assets_web_dark": [
            "mrp_plm/static/src/scss/mrp_plm.dark.scss",
        ],
        "web.report_assets_common": [
            "mrp_plm/static/src/scss/mrp_plm_report.scss",
        ],
    },
    "installable": True,
    "application": True,
}
