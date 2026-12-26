# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Intrastat Reports",
    "summary": "EU Intrastat codes, goods and services reports, invoice metadata, and returns",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_reports"],
    "data": [
        "security/ir.access.csv",
        "data/intrastat_codes_data.xml",
        "data/intrastat_report.xml",
        "views/account_intrastat_code_views.xml",
        "views/account_move_views.xml",
        "views/product_views.xml",
        "views/account_return_views.xml",
        "views/res_config_settings_views.xml",
        "views/report_invoice.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_intrastat/static/src/scss/account_intrastat_report.scss",
            "account_intrastat/static/src/components/account_report_intrastat_filter.xml",
            "account_intrastat/static/src/components/account_report_intrastat_filter.js",
            "account_intrastat/static/src/components/m2o_cell_with_extra_fields.xml",
            "account_intrastat/static/src/components/m2o_cell_with_extra_fields.js",
            "account_intrastat/static/src/xml/intrastat_warnings.xml",
        ],
        "web.assets_web_dark": [
            "account_intrastat/static/src/scss/account_intrastat_report.scss",
            "account_intrastat/static/src/scss/account_intrastat_report.dark.scss",
        ],
    },
    "installable": True,
    "application": False,
}
