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
        attendance_by_payslip = self._get_attendance_by_payslip()
        for slip in self:
            slip.attendance_count = len(attendance_by_payslip.get(slip, []))

    def _get_attendance_by_payslip(self):  # att-bridge
        """Return validated attendances linked per payslip in one grouped pass.

        Attendance records are fetched once for all employees covered by the
        payslips and split back across each payslip period; the result matches
        the baseline per-payslip period search.
        """
        attendance_model = self.env["hr.attendance"].sudo()  # att-bridge
        result = {slip: attendance_model.browse() for slip in self}
        valid_slips = self.filtered(
            lambda slip: slip.employee_id and slip.date_from and slip.date_to
        )
        if not valid_slips:
            return result
        date_start = min(valid_slips.mapped("date_from"))
        date_end = max(valid_slips.mapped("date_to"))
        attendances = attendance_model.search(
            [
                ("employee_id", "in", valid_slips.mapped("employee_id").ids),
                ("state", "=", "validated"),
                (
                    "check_in",
                    ">=",
                    datetime.combine(date_start, time.min),  # att-bridge
                ),
                (
                    "check_in",
                    "<",
                    datetime.combine(date_end + timedelta(days=1), time.min),
                ),
            ]
        )
        by_employee = {}
        for attendance in attendances:
            by_employee.setdefault(attendance.employee_id.id, []).append(
                attendance
            )
        for slip in valid_slips:
            period_start = datetime.combine(slip.date_from, time.min)
            period_end = datetime.combine(
                slip.date_to + timedelta(days=1), time.min
            )
            linked = attendance_model.browse()
            for attendance in by_employee.get(slip.employee_id.id, []):
                if period_start <= attendance.check_in < period_end:
                    linked |= attendance
            result[slip] = linked
        return result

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
