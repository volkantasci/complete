# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta  # att-bridge

from odoo import models as odoo_models  # att-bridge


class AttendancePayrollRunBridge(odoo_models.Model):  # att-bridge
    _inherit = "hr.payslip.run"

    def _get_start_payrun_warnings(  # att-bridge
        self, versions=None, date_start=None, date_end=None  # att-bridge
    ):
        warnings = super()._get_start_payrun_warnings(  # att-bridge
            versions=versions,
            date_start=date_start,
            date_end=date_end,
        )
        attendance_warnings = (
            self._get_unapproved_attendance_warnings(  # att-bridge
                versions=versions,
                date_start=date_start,
                date_end=date_end,
            )
        )
        if not attendance_warnings:
            return warnings
        if isinstance(warnings, list):  # att-bridge
            return warnings + attendance_warnings  # att-bridge
        return attendance_warnings

    def _get_unapproved_attendance_warnings(  # att-bridge
        self, versions=None, date_start=None, date_end=None  # att-bridge
    ):
        self.ensure_one()
        date_start = date_start or self.date_start  # att-bridge
        date_end = date_end or self.date_end  # att-bridge
        if not (date_start and date_end):  # att-bridge
            return []
        if versions:
            employee_ids = versions.mapped("employee_id").ids  # att-bridge
        else:
            employee_ids = (
                self.sudo().slip_ids.mapped("employee_id").ids  # att-bridge
            )
        if not employee_ids:
            return []
        draft_attendances = (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "in", employee_ids),  # att-bridge
                    ("employee_id.attendance_based", "=", True),  # att-bridge
                    (
                        "check_in",
                        ">=",
                        datetime.combine(date_start, time.min),  # att-bridge
                    ),
                    (
                        "check_in",
                        "<",
                        datetime.combine(
                            date_end + timedelta(days=1), time.min  # att-bridge
                        ),
                    ),
                    ("check_out", "=", False),
                ]
            )
        )
        if not draft_attendances:
            return []
        return [
            {
                "name": self.env._('Unapproved Draft Attendances'),  # att-bridge
                "description": self.env._(
                    '%(count)s draft attendance(s) without check-out remain unapproved for '
                    'attendance-based employees in the pay run period.',  # att-bridge
                    count=len(draft_attendances),  # att-bridge
                ),
                "res_model": "hr.attendance",  # att-bridge
                "res_ids": draft_attendances.ids,  # att-bridge
            }
        ]
