# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models

_ATTENDANCE_BASED_GROUPS = "base.group_system,hr.group_hr_manager,hr_payroll.group_hr_payroll_user"


class AttendanceBasedEmployee(odoo_models.Model):
    _inherit = "hr.employee"

    attendance_based = odoo_fields.Boolean(
        string='Attendance Based',
        groups=_ATTENDANCE_BASED_GROUPS,
        help='Compute this employee salary from recorded attendances instead of a fixed wage.',
    )


class AttendanceBasedVersion(odoo_models.Model):
    _inherit = "hr.version"

    attendance_based = odoo_fields.Boolean(
        string='Attendance Based',
        groups=_ATTENDANCE_BASED_GROUPS,
        help='Compute this contract version salary from recorded attendances.',
    )
