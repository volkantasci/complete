# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Project Enterprise HR',
    'summary': 'HR bridge binding task assignees to their employee resource so the '
               'Gantt timelines shade the days outside the HR contract periods',
    'version': '20.0.1.0.0',
    'category': 'Services/Project',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': ['project_enterprise', 'hr'],
    'auto_install': True,
    'application': False,
    'installable': True,
    'assets': {
        'web.assets_backend_lazy': [
            'project_enterprise_hr/static/src/working_periods.js',
            'project_enterprise_hr/static/src/task_gantt.js',
            'project_enterprise_hr/static/src/project_gantt.js',
            'project_enterprise_hr/static/src/project_enterprise_hr.scss',
        ],
        'web.assets_backend_lazy_dark': [
            # loaded in the dark scheme after web.assets_backend_lazy
            'project_enterprise_hr/static/src/project_enterprise_hr.dark.scss',
        ],
    },
}