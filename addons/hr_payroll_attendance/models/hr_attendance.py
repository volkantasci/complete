# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)
from odoo.exceptions import UserError  # att-bridge

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"  # att-bridge


class AttendancePayrollBridge(odoo_models.Model):  # att-bridge
    _inherit = "hr.attendance"

    category_options_ids = odoo_fields.Many2many(  # att-bridge
        "hr.salary.rule.category",
        string='Payroll Options',
        groups=_PAYROLL_GROUPS,
        help='Premium pay categories applied to this attendance when computing payslips.',
    )
    payslip_id = odoo_fields.Many2one(  # att-bridge
        "hr.payslip",
        string='Payslip',
        compute="_compute_payslip_id",  # att-bridge
        store=True,
        groups=_PAYROLL_GROUPS,
    )
    show_payroll_options = odoo_fields.Boolean(  # att-bridge
        compute="_compute_show_payroll_options",  # att-bridge
        groups=_PAYROLL_GROUPS,
    )

    @odoo_api.depends("category_options_ids", "employee_id.attendance_based")
    def _compute_show_payroll_options(self):  # att-bridge
        for rec in self:
            rec.show_payroll_options = bool(
                rec.category_options_ids or rec.employee_id.sudo().attendance_based
            )

    @odoo_api.depends("employee_id", "check_in", "check_out")
    def _compute_payslip_id(self):  # att-bridge
        payslip_sudo = self.env["hr.payslip"].sudo()  # att-bridge
        for attendance in self:
            attendance.payslip_id = payslip_sudo  # att-bridge
            employee = attendance.employee_id  # att-bridge
            if not employee or not attendance.check_in:  # att-bridge
                continue
            slip = payslip_sudo.search(
                [
                    ("employee_id", "=", employee.id),  # att-bridge
                    ("state", "in", ("validated", "paid")),  # att-bridge
                    (
                        "date_from",
                        "<=",
                        (
                            attendance.check_out
                            or attendance.check_in
                        ).date(),
                    ),
                    ("date_to", ">=", attendance.check_in.date()),  # att-bridge
                ],
                limit=1,
            )
            attendance.payslip_id = slip  # att-bridge

    def action_open_payslip(self):  # att-bridge
        self.ensure_one()
        if not self.payslip_id:
            raise UserError(
                self.env._(
                    'No validated payslip covers this attendance period.'  # att-bridge
                )
            )
        return {
            "type": "ir.actions.act_window",  # att-bridge
            "name": self.env._('Payslip'),  # att-bridge
            "res_model": "hr.payslip",
            "view_mode": "form",
            "res_id": self.payslip_id.id,  # att-bridge
            "target": "current",
        }
