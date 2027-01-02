# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Project Time Off',
    'summary': 'Links projects and tasks to the time off of their team members',
    'version': '20.0.1.0.0',
    'category': 'Services/Project',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': ['project', 'hr_holidays'],
    'auto_install': True,
    'application': False,
    'installable': True,
    'data': [
        'views/project_views.xml',
    ],
}
