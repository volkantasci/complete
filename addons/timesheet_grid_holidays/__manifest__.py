# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Timesheets and Timeoff',
    'summary': 'Links the timesheet grid to approved time off and public holidays',
    'version': '20.0.1.0.0',
    'category': 'Services/Timesheets',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': ['timesheet_grid', 'hr_holidays'],
    'auto_install': True,
    'application': False,
    'installable': True,
    'assets': {
        'web.assets_backend': [
            'timesheet_grid_holidays/static/src/timesheet_grid_holidays.scss',
            'timesheet_grid_holidays/static/src/timesheet_grid_holidays.js',
        ],
    },
}
