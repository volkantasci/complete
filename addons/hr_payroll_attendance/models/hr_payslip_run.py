# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta  # att-bridge

from odoo import models as odoo_models  # att-bridge


class AttendancePayrollRunBridge(odoo_models.Model):  # att-bridge
    _inherit = "hr.payslip.run"

    def _get_start_payrun_warnings(  # att-bridge
        self, versions=None, date_start=None, date_end=None  # att-bridge
    ):
        warnings = super()._get_start_payrun_warnings()  # att-bridge
        attendance_warnings = (  # att-bridge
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

    def _get_attendance_review_versions(  # att-bridge
        self, versions=None  # att-bridge
    ):
        """Return versions whose worked time is not driven by recorded attendance.

        The attendance follow-up checks use the negative of the
        ``has_attendance_worked_time()`` helper, so scheduled-time versions are
        reviewed while attendance-driven versions are not warned here.
        """
        if versions is None:
            versions = self.version_ids  # att-bridge
            if not versions and self.employee_type_ids:  # att-bridge
                versions = self.env["hr.version"].sudo().search(  # att-bridge
                    [
                        ("company_id", "=", self.company_id.id),
                        ("employee_type_id", "in", self.employee_type_ids.ids),
                    ]
                )
            if not versions:
                versions = self.sudo().slip_ids.mapped("version_id")  # att-bridge
        return versions.filtered(
            lambda version: not version.has_attendance_worked_time()
        )

    def _get_unapproved_attendance_warnings(  # att-bridge
        self, versions=None, date_start=None, date_end=None  # att-bridge
    ):
        self.ensure_one()
        date_start = date_start or self.date_start  # att-bridge
        date_end = date_end or self.date_end  # att-bridge
        if not (date_start and date_end):  # att-bridge
            return []
        review_versions = self._get_attendance_review_versions(
            versions=versions
        )
        employee_ids = review_versions.mapped("employee_id").ids
        if not employee_ids:
            return []
        candidates = (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "in", employee_ids),  # att-bridge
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
                ]
            )
        )
        draft_attendances = candidates.filtered(
            lambda attendance: attendance.state == "draft"
            or (not attendance.check_out and attendance.state != "refused")
        )
        if not draft_attendances:
            return []
        return [
            {
                "name": self.env._("Attendances to Review"),  # att-bridge
                "description": self.env._(
                    "%(count)s draft attendance(s) overlap the pay run period for "
                    "employees whose worked time follows their schedule. Review "
                    "them or record the worked time before validating the payslips.",  # att-bridge
                    count=len(draft_attendances),  # att-bridge
                ),
                "res_model": "hr.attendance",  # att-bridge
                "res_ids": draft_attendances.ids,  # att-bridge
                "button_name": self.env._("Record Time"),  # att-bridge
                "color": "warning",  # att-bridge
                "records": [  # att-bridge
                    attendance.display_name for attendance in draft_attendances[:50]
                ],
            }
        ]
