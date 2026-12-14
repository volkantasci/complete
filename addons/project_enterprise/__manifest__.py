# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Project Enterprise',
    'summary': 'Gantt and Map planning for projects: scheduled ranges, capacity warnings, '
               'smart scheduling and schedule printing',
    'version': '20.0.1.0.0',
    'category': 'Services/Project',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': [
        'project',
        'web_map',
        'web_gantt',
    ],
    'auto_install': True,
    'application': False,
    'installable': True,
    'data': [
        'report/task_schedule_report.xml',
        'data/report_data.xml',
        'data/view_mode_updates.xml',
        'views/project_task_views.xml',
        'views/project_task_gantt_views.xml',
        'views/project_project_views.xml',
        'views/portal_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'project_enterprise/static/src/planned_range_widget.js',
            'project_enterprise/static/src/highlight_project_task_search_model.js',
            'project_enterprise/static/src/auto_plan_dialog.js',
            'project_enterprise/static/src/task_list.js',
            'project_enterprise/static/src/task_kanban.js',
            'project_enterprise/static/src/task_schedule_print.js',
            'project_enterprise/static/src/task_calendar.js',
            'project_enterprise/static/src/project_enterprise_templates.xml',
            'project_enterprise/static/src/project_enterprise.scss',
        ],
        'web.assets_backend_lazy': [
            'project_enterprise/static/src/auto_plan_controller_mixin.js',
            'project_enterprise/static/src/capacity_bars.js',
            'project_enterprise/static/src/task_gantt.js',
            'project_enterprise/static/src/project_gantt.js',
            'project_enterprise/static/src/task_sharing_gantt.js',
            'project_enterprise/static/src/task_map.js',
            'project_enterprise/static/src/milestones_popover.js',
            'project_enterprise/static/src/project_enterprise_gantt.scss',
        ],
        'web.assets_backend_lazy_dark': [
            # loaded in the dark scheme after web.assets_backend_lazy
            'project_enterprise/static/src/project_enterprise_gantt.dark.scss',
        ],
        'web.assets_web_dark': [
            # loaded only in the dark scheme, after the light rules above
            'project_enterprise/static/src/project_enterprise.dark.scss',
        ],
    },
}
