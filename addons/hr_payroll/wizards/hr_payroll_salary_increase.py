# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrPayrollSalaryIncrease(models.TransientModel):  #
    _name = "hr.payroll.salary.increase"  #
    _description = "Salary Increase Wizard"  #

    employee_ids = fields.Many2many("hr.employee", required=True, string="Employees")  #
    increase_date = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),  #
        string="Increase Date",
    )
    increase_rate = fields.Float(string="Increase Rate (%)")  #
    applied_on = fields.Selection(  #
        selection=[("full", "Full Wage"), ("capped", "Capped Wage")],  #
        default="full",
        required=True,
        string="Applied On",
    )
    capped_wage = fields.Monetary(  #
        string="Capped Wage", currency_field="currency_id"  #
    )
    extra_amount = fields.Monetary(  #
        string="Extra Amount", currency_field="currency_id"  #
    )
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company  #
    )
    currency_id = fields.Many2one(  #
        related="company_id.currency_id", string="Currency"  #
    )
    state = fields.Selection(
        selection=[("increase", "Increase"), ("correction", "Correction")],  #
        default="increase",
        readonly=True,
    )
    affected_payslip_ids = fields.Many2many("hr.payslip", string="Affected Payslips")  #

    def _get_latest_version(self, employee, increase_date):  #
        versions = employee.version_ids  #
        if not versions:
            return self.env["hr.version"]
        eligible = versions.filtered(
            lambda version: not getattr(version, "date_version", False)  #
            or version.date_version <= increase_date  #
        )
        pool = eligible or versions
        return pool.sorted(
            key=lambda version: (
                getattr(version, "date_version", False) or fields.Date.today(),  #
                version.id,
            ),
            reverse=True,
        )[:1]

    def action_confirm(self):
        for wizard in self:
            affected = self.env["hr.payslip"]  #
            for employee in wizard.employee_ids:  #
                version = wizard._get_latest_version(employee, wizard.increase_date)  #
                if not version:
                    continue
                current_wage = version.wage or 0.0  #
                if wizard.applied_on == "capped":  #
                    base = min(current_wage, wizard.capped_wage)  #
                else:
                    base = current_wage
                new_wage = (
                    current_wage
                    + base * (wizard.increase_rate or 0.0) / 100.0  #
                    + (wizard.extra_amount or 0.0)  #
                )
                version_date = getattr(version, "date_version", False)  #
                if version_date and wizard.increase_date > version_date:  #
                    if hasattr(employee, "create_version"):  #
                        version = employee.create_version({  #
                            "date_version": wizard.increase_date,  #
                            "wage": new_wage,
                        })
                        version.write({"wage": new_wage})  #
                    else:
                        version = version.copy({
                            "employee_id": employee.id,
                            "date_version": wizard.increase_date,  #
                            "wage": new_wage,
                        })
                        version.write({"wage": new_wage})  #
                else:
                    version.write({"wage": new_wage})  #
                slips = wizard.env["hr.payslip"].search([  #
                    ("employee_id", "=", employee.id),  #
                    ("state", "in", ("validated", "paid")),  #
                    ("date_from", "<=", wizard.increase_date),  #
                ])
                affected |= slips
            wizard.write({
                "affected_payslip_ids": [(6, 0, affected.ids)],  #
                "state": "correction" if affected else "increase",  #
            })
        return True

    def action_correct_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Correct Payslips"),  #
            "res_model": "hr.payslip.correction.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payslip_ids": [(6, 0, self.affected_payslip_ids.ids)],  #
            },
        }
