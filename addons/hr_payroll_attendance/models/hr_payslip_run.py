# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import models as odoo_models


class AttendancePayrollRunBridge(odoo_models.Model):
    _inherit = "hr.payslip.run"

    def _get_start_payrun_warnings(
        self, versions=None, date_start=None, date_end=None
    ):
        warnings = super()._get_start_payrun_warnings(
            versions=versions,
            date_start=date_start,
            date_end=date_end,
        )
        attendance_warnings = (
            self._get_unapproved_attendance_warnings(
                versions=versions,
                date_start=date_start,
                date_end=date_end,
            )
        )
        if not attendance_warnings:
            return warnings
        if isinstance(warnings, list):
            return warnings + attendance_warnings
        return attendance_warnings

    def _get_unapproved_attendance_warnings(
        self, versions=None, date_start=None, date_end=None
    ):
        self.ensure_one()
        date_start = date_start or self.date_start
        date_end = date_end or self.date_end
        if not (date_start and date_end):
            return []
        if versions:
            employee_ids = versions.mapped("employee_id").ids
        else:
            employee_ids = (
                self.sudo().slip_ids.mapped("employee_id").ids
            )
        if not employee_ids:
            return []
        draft_attendances = (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "in", employee_ids),
                    ("employee_id.attendance_based", "=", True),
                    (
                        "check_in",
                        ">=",
                        datetime.combine(date_start, time.min),
                    ),
                    (
                        "check_in",
                        "<",
                        datetime.combine(
                            date_end + timedelta(days=1), time.min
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
                "name": self.env._('Unapproved Draft Attendances'),
                "description": self.env._(
                    '%(count)s draft attendance(s) without check-out remain unapproved for '
                    'attendance-based employees in the pay run period.',
                    count=len(draft_attendances),
                ),
                "res_model": "hr.attendance",
                "res_ids": draft_attendances.ids,
            }
        ]
