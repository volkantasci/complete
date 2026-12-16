# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta  # att-bridge

from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"  # att-bridge


class AttendancePayslipBridge(odoo_models.Model):  # att-bridge
    _inherit = "hr.payslip"

    attendance_count = odoo_fields.Integer(  # att-bridge
        string='Attendances',
        compute="_compute_attendance_count",  # att-bridge
        groups=_PAYROLL_GROUPS,
    )
    attendance_based = odoo_fields.Boolean(  # att-bridge
        string='Attendance Based',
        related="version_id.attendance_based",  # att-bridge
        groups=_PAYROLL_GROUPS,
    )

    @odoo_api.depends("employee_id", "date_from", "date_to")
    def _compute_attendance_count(self):  # att-bridge
        attendance_sudo = self.env["hr.attendance"].sudo()  # att-bridge
        for slip in self:
            if (
                not slip.employee_id
                or not slip.date_from
                or not slip.date_to
            ):
                slip.attendance_count = 0
                continue
            slip.attendance_count = attendance_sudo.search_count(  # att-bridge
                [
                    ("employee_id", "=", slip.employee_id.id),  # att-bridge
                    (
                        "check_in",
                        ">=",
                        datetime.combine(slip.date_from, time.min),  # att-bridge
                    ),
                    (
                        "check_in",
                        "<",
                        datetime.combine(
                            slip.date_to + timedelta(days=1), time.min  # att-bridge
                        ),
                    ),
                ]
            )

    def action_open_attendances(self):  # att-bridge
        self.ensure_one()
        if not self.employee_id:
            return self.env.ref("hr_attendance.hr_attendance_action")  # att-bridge
        date_start = datetime.combine(  # att-bridge
            self.date_from or odoo_fields.Date.today(), time.min  # att-bridge
        )
        date_end = datetime.combine(  # att-bridge
            (self.date_to or odoo_fields.Date.today())  # att-bridge
            + timedelta(days=1),
            time.min,
        )
        return {
            "type": "ir.actions.act_window",  # att-bridge
            "name": self.env._('Attendances'),  # att-bridge
            "res_model": "hr.attendance",  # att-bridge
            "view_mode": "list,form",
            "domain": [
                ("employee_id", "=", self.employee_id.id),  # att-bridge
                ("check_in", ">=", date_start),  # att-bridge
                ("check_in", "<", date_end),  # att-bridge
            ],
            "context": {
                "default_employee_id": self.employee_id.id,  # att-bridge
                "search_default_employee_id": self.employee_id.id,  # att-bridge
            },
        }
