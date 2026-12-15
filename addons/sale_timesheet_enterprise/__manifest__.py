# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Sales Timesheet Enterprise",
    "summary": "Timesheet invoicing policy, billable targets, KPI and leaderboard",
    "version": "20.0.1.0.0",
    "category": "Services/Timesheets",  # timesheet enterprise
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "sale_timesheet",
        "timesheet_grid",
    ],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "security/ir.access.csv",
        "data/hr_timesheet_tip_data.xml",
        "views/hr_timesheet_tip_views.xml",
        "views/edit_billable_time_target_views.xml",
        "views/res_config_settings_views.xml",
        "views/hr_employee_views.xml",  # employee target views
        "views/account_analytic_line_views.xml",
        "views/timesheets_analysis_report_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sale_timesheet_enterprise/static/src/**/*",
        ],
    },
}
