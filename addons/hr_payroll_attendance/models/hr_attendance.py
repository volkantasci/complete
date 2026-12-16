# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    category_options_ids = fields.Many2many(
        "hr.salary.rule.category",
        string="Payroll Options",
        groups=_PAYROLL_GROUPS,
        help=
            "Premium pay categories applied to this attendance when computing payslips.",
    )
    payslip_id = fields.Many2one(
        "hr.payslip",
        string="Payslip",
        compute="_compute_payslip_id",
        store=True,
        groups=_PAYROLL_GROUPS,
    )

    @api.depends("employee_id", "check_in", "check_out")
    def _compute_payslip_id(self):
        payslip_sudo = self.env["hr.payslip"].sudo()
        for attendance in self:
            attendance.payslip_id = payslip_sudo
            employee = attendance.employee_id
            if not employee or not attendance.check_in:
                continue
            slip = payslip_sudo.search(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "in", ("validated", "paid")),
                    ("date_from", "<=", (attendance.check_out or attendance.check_in).date()),
                    ("date_to", ">=", attendance.check_in.date()),
                ],
                limit=1,
            )
            attendance.payslip_id = slip

    def action_open_payslip(self):
        self.ensure_one()
        if not self.payslip_id:
            raise UserError(
                self.env._("No validated payslip covers this attendance period.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Payslip"),
            "res_model": "hr.payslip",
            "view_mode": "form",
            "res_id": self.payslip_id.id,
            "target": "current",
        }
