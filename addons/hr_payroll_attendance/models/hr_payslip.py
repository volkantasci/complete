# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class AttendancePayslipBridge(odoo_models.Model):
    _inherit = "hr.payslip"

    attendance_count = odoo_fields.Integer(
        string='Attendances',
        compute="_compute_attendance_count",
        groups=_PAYROLL_GROUPS,
    )
    attendance_based = odoo_fields.Boolean(
        string='Attendance Based',
        related="version_id.attendance_based",
        groups=_PAYROLL_GROUPS,
    )

    @odoo_api.depends("employee_id", "date_from", "date_to")
    def _compute_attendance_count(self):
        attendance_sudo = self.env["hr.attendance"].sudo()
        for slip in self:
            if (
                not slip.employee_id
                or not slip.date_from
                or not slip.date_to
            ):
                slip.attendance_count = 0
                continue
            slip.attendance_count = attendance_sudo.search_count(
                [
                    ("employee_id", "=", slip.employee_id.id),
                    (
                        "check_in",
                        ">=",
                        datetime.combine(slip.date_from, time.min),
                    ),
                    (
                        "check_in",
                        "<",
                        datetime.combine(
                            slip.date_to + timedelta(days=1), time.min
                        ),
                    ),
                ]
            )

    def action_open_attendances(self):
        self.ensure_one()
        if not self.employee_id:
            return self.env.ref("hr_attendance.hr_attendance_action")
        date_start = datetime.combine(
            self.date_from or odoo_fields.Date.today(), time.min
        )
        date_end = datetime.combine(
            (self.date_to or odoo_fields.Date.today())
            + timedelta(days=1),
            time.min,
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Attendances'),
            "res_model": "hr.attendance",
            "view_mode": "list,form",
            "domain": [
                ("employee_id", "=", self.employee_id.id),
                ("check_in", ">=", date_start),
                ("check_in", "<", date_end),
            ],
            "context": {
                "default_employee_id": self.employee_id.id,
                "search_default_employee_id": self.employee_id.id,
            },
        }
