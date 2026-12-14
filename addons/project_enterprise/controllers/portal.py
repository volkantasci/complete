# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _
from odoo.addons.project.controllers.portal import ProjectCustomerPortal


class ProjectEnterpriseCustomerPortal(ProjectCustomerPortal):
    """Leaf extension of the customer portal controller (routing-map merge).

    Adds the planned start ordering to the task list search bar so portal
    users can sort shared tasks by their planned date window.
    """

    def _task_get_searchbar_sortings(self, milestones_allowed, project=False):
        sortings = super()._task_get_searchbar_sortings(milestones_allowed, project=project)
        sortings['planned_date_begin asc'] = {
            'label': _('Planned Date'),
            'order': 'planned_date_begin asc, date_deadline asc',
            'sequence': 70,
        }
        return sortings