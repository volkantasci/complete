# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Timesheets",
    "summary": (
        "Track time & costs with editable weekly/monthly grid, live systray timer, "
        "validation, and automated reminders"
    ),
    "version": "20.0.2.0.0",
    "category": "Services/Timesheets",
    "sequence": 65,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/timesheet_grid.png",
    "depends": [
        "web_grid",
        "hr_timesheet",
        "timer",
    ],
    "auto_install": ["web_grid", "hr_timesheet"],
    "data": [
        "security/timesheet_security.xml",
        "security/ir.access.csv",
        "data/timesheet_grid_data.xml",
        "views/timesheet_grid_views.xml",
        "views/hr_employee_views.xml",
        "views/res_config_settings_views.xml",
        "views/wizard_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "timesheet_grid/static/src/**/*",
            ("remove", "timesheet_grid/static/src/**/*.dark.scss"),
            ("remove", "timesheet_grid/static/src/views/timesheet_validation_pivot/**/*"),
        ],
        "web.assets_web_dark": [
            "timesheet_grid/static/src/**/*.dark.scss",
        ],
        "web.assets_backend_lazy": [
            "timesheet_grid/static/src/views/timesheet_validation_pivot/**/*",
        ],
        "web.assets_unit_tests": [
            "timesheet_grid/static/tests/**/*.test.js",
        ],
        "web.assets_tests": [
            "timesheet_grid/static/tests/tours/**/*",
        ],
    },
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": True,
}
