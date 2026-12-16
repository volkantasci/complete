# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


def payroll_closing_date_selection(_self=None):  #
    selection = [(str(day), str(day)) for day in range(1, 32)]  #
    selection.append(("last_day", "Last day of the pay month"))  #
    return selection


class HrEmployeeType(models.Model):  #
    _inherit = "hr.employee.type"

    payroll_closing_date = fields.Selection(  #
        selection=payroll_closing_date_selection,  #
        string="Payroll Closing Date",  #
    )
    payroll_auto_post = fields.Boolean(string="Auto Post Pay Run", default=False)  #
