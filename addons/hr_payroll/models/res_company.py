# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #

from .hr_employee_type import payroll_closing_date_selection  #


class ResCompany(models.Model):  #
    _inherit = "res.company"

    first_payrun_date = fields.Date(string="First Payrun Date")  #
    payroll_closing_date = fields.Selection(  #
        selection=payroll_closing_date_selection,  #
        string="Payroll Closing Date",  #
    )
    ytd_reset_day = fields.Integer(string="YTD Reset Day", default=1)  #
    ytd_reset_month = fields.Integer(string="YTD Reset Month", default=1)  #
    payslip_generate_and_send_trigger = fields.Selection(  #
        selection=[
            ("on_confirmed", "When Confirmed"),  #
            ("on_paid", "When Paid"),
            ("never", "Manually"),
        ],
        string="Send Payslips To Employees",  #
        default="on_confirmed",
    )
    deferred_time_off_manager = fields.Many2one(  #
        "res.users", string="Deferred Time Off Responsible"  #
    )
    payroll_config_ids = fields.One2many(  #
        "payroll.config.settings", "company_id", string="Payroll Configurations"  #
    )
    current_payroll_config_id = fields.Many2one(  #
        "payroll.config.settings",
        compute="_compute_current_payroll_config_id",  #
        string="Current Payroll Configuration",  #
    )
    module_hr_payroll_account_iso20022 = fields.Boolean(  #
        string="SEPA Payments", default=False  #
    )
    contract_expiration_notice_days = fields.Integer(  #
        string="Contract Expiration Notice Period", default=30  #
    )
    work_permit_expiration_notice_days = fields.Integer(  #
        string="Work Permit Expiration Notice Period", default=30  #
    )

    @api.depends("payroll_config_ids", "payroll_config_ids.date_version")  #
    def _compute_current_payroll_config_id(self):  #
        today = fields.Date.context_today(self)  #
        for company in self:
            configs = company.payroll_config_ids.filtered(  #
                lambda config: not config.date_version or config.date_version <= today  #
            ).sorted("date_version", reverse=True)  #
            company.current_payroll_config_id = configs[:1]  #
