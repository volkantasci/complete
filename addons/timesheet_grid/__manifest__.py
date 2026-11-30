# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Timesheets",
    "summary": "Track time & costs with editable weekly grid, live timers, and validation",
    "version": "20.0.1.0.0",
    "category": "Services/Timesheets",
    "sequence": 65,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/timesheet_grid.png",
    "depends": [
        "hr_timesheet",
        "complete_web_grid",
        "timer",
        "hr_timesheet_time_control",
        "hr_timesheet_task_domain",
        "sale_timesheet_invoice_link",
    ],
    "data": [
        "security/ir.access.csv",
        "views/timesheet_grid_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": True,
}
