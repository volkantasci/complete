# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #

from ..models.hr_employee_type import payroll_closing_date_selection  #


class HrPayrollSetScheduleWizard(models.TransientModel):  #
    _name = "hr.payroll.set.schedule.wizard"  #
    _description = "Payroll Schedule Setup Wizard"  #

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company  #
    )
    first_payrun_date = fields.Date(string="First Payrun Date")  #
    payroll_closing_date = fields.Selection(  #
        selection=payroll_closing_date_selection,  #
        string="Payroll Closing Date",  #
    )
    resource_calendar_id = fields.Many2one(  #
        "resource.calendar", string="Working Schedule"  #
    )

    def action_save(self):
        for wizard in self:
            values = {
                "first_payrun_date": wizard.first_payrun_date,  #
                "payroll_closing_date": wizard.payroll_closing_date,  #
            }
            if "resource_calendar_id" in wizard.company_id._fields:  #
                values["resource_calendar_id"] = wizard.resource_calendar_id.id  #
            wizard.company_id.write(values)  #
        return True
