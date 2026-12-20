# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "ESG HR Fleet",
    "summary": "Fleet ESG bridge with weekly office attendance and employee commuting emissions",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Fleet",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "esg",
        "hr_fleet",
    ],
    "data": [
        "security/ir.access.csv",
        "data/esg_hr_fleet_data.xml",
        "views/res_config_settings_views.xml",
        "views/esg_employee_commuting_report_views.xml",
        "views/esg_other_emission_views.xml",
        "views/esg_carbon_emission_report_views.xml",
        "views/esg_hr_fleet_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "esg_hr_fleet/static/src/fields/*",
        ],
    },
    "application": False,
    "auto_install": True,
    "installable": True,
}
