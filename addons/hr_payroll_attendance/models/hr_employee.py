# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

_ATTENDANCE_BASED_GROUPS = (
    "base.group_system,hr.group_hr_manager,hr_payroll.group_hr_payroll_user"
)


class HrEmployeeAttendanceBased(models.Model):
    _inherit = "hr.employee"

    attendance_based = fields.Boolean(
        string="Attendance Based",
        groups=_ATTENDANCE_BASED_GROUPS,
        help=
            "Compute this employee salary from recorded attendances instead of a fixed wage.",
    )


class HrVersionAttendanceBased(models.Model):
    _inherit = "hr.version"

    attendance_based = fields.Boolean(
        string="Attendance Based",
        groups=_ATTENDANCE_BASED_GROUPS,
        help=
            "Compute this contract version salary from recorded attendances.",
    )
