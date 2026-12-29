# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Complete Workcenter Costing',
    'summary': 'Workcenter cost components, cost analysis report and live cost',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing/Manufacturing',
    'sequence': 101,
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'depends': [
        'mrp_account_enterprise',
    ],
    'data': [
        'security/ir.access.csv',
        'views/mrp_workcenter_views.xml',
        'views/workcenter_cost_views.xml',
        'views/workcenter_live_cost_views.xml',
    ],
    'installable': True,
    'application': False,
}
