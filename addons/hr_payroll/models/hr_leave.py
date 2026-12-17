# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrLeave(models.Model):
    _inherit = "hr.leave"

    payslip_state = fields.Selection(  #
        selection=[
            ("normal", "To Compute"),
            ("done", "Computed"),
            ("blocked", "Blocked"),
        ],
        string="Payslip State",
        default="normal",
        tracking=True,
    )
    payslip_count = fields.Integer(  #
        compute="_compute_payslip_count",
        groups="hr_payroll.group_hr_payroll_user",
    )
    category_options_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_leave_category_rel",
        "leave_id",
        "category_id",
        string="Payroll Options",
        groups="hr_payroll.group_hr_payroll_user",
        copy=False,
    )
    options_on_work_entry_type_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        compute="_compute_options_on_work_entry_type_ids",  #
        string="Options On Work Entry Type",  #
        groups="hr_payroll.group_hr_payroll_user",
    )
    issues = fields.Json(string="Issues", default=list, store=True)  #

    def _get_related_payslips(self):  #
        self.ensure_one()
        domain = [
            ("employee_id", "=", self.employee_id.id),  #
            ("state", "!=", "cancel"),
        ]
        if self.date_from:
            domain.append(("date_to", ">=", fields.Date.to_date(self.date_from)))  #
        if self.date_to:
            domain.append(("date_from", "<=", fields.Date.to_date(self.date_to)))  #
        return self.env["hr.payslip"].search(domain)  #

    @api.depends("employee_id", "date_from", "date_to")  #
    def _compute_payslip_count(self):  #
        for leave in self:
            leave.payslip_count = (
                len(leave._get_related_payslips()) if leave.employee_id else 0  #
            )

    @api.depends("work_entry_type_id", "work_entry_type_id.optional_category_ids",  #
                 "category_options_ids")
    def _compute_options_on_work_entry_type_ids(self):  #
        for leave in self:
            options = leave.work_entry_type_id.optional_category_ids  #
            leave.options_on_work_entry_type_ids = options | leave.category_options_ids  #

    def action_adjust_corresponding_payslip(self):  #
        self.ensure_one()
        return self.action_open_payslips()  #

    def action_open_payslips(self):  #
        self.ensure_one()
        domain = [("employee_id", "=", self.employee_id.id)]  #
        if self.date_from:
            domain.append(("date_to", ">=", fields.Date.to_date(self.date_from)))  #
        if self.date_to:
            domain.append(("date_from", "<=", fields.Date.to_date(self.date_to)))  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": domain,
        }
