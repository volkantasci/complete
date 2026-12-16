# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields  # att-bridge
from odoo import models as odoo_models  # att-bridge

_ATTENDANCE_BASED_GROUPS = "base.group_system,hr.group_hr_manager,hr_payroll.group_hr_payroll_user"


class AttendanceBasedEmployee(odoo_models.Model):  # att-bridge
    _inherit = "hr.employee"

    attendance_based = odoo_fields.Boolean(  # att-bridge
        string='Attendance Based',
        groups=_ATTENDANCE_BASED_GROUPS,  # att-bridge
        help='Compute this employee salary from recorded attendances instead of a fixed wage.',
    )


class AttendanceBasedVersion(odoo_models.Model):  # att-bridge
    _inherit = "hr.version"

    attendance_based = odoo_fields.Boolean(  # att-bridge
        string='Attendance Based',
        groups=_ATTENDANCE_BASED_GROUPS,  # att-bridge
        help='Compute this contract version salary from recorded attendances.',  # att-bridge
    )
