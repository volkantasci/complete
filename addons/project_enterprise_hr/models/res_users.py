# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _get_project_task_resource(self):
        """The employee's resource backs this user's task planning.

        With the HR bridge installed, Gantt unavailability, working periods and
        smart scheduling resolve per person through the employee's resource
        instead of falling back on the company calendars. Users without an
        employee — or with an employee carrying no resource — keep the empty
        ``resource.resource`` default of the base hook.
        """
        return self.employee_id.resource_id