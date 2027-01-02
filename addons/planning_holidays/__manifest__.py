# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Planning Time Off',
    'summary': 'Show time off and public holidays on the planning schedule and warn on overlaps',
    'version': '20.0.1.0.0',
    'category': 'Services/Planning',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': ['planning', 'hr_holidays'],
    'auto_install': True,
    'application': False,
    'installable': True,
    'data': [
        'views/planning_slot_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'planning_holidays/static/src/planning_holidays.scss',
            'planning_holidays/static/src/planning_holidays_gantt.js',
        ],
    },
}
