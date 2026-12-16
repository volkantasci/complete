# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class ResConfigSettings(models.TransientModel):  #
    _inherit = "res.config.settings"  #

    first_payrun_date = fields.Date(  #
        related="company_id.first_payrun_date", readonly=False  #
    )
    payroll_closing_date = fields.Selection(  #
        related="company_id.payroll_closing_date", readonly=False  #
    )
    ytd_reset_day = fields.Integer(  #
        related="company_id.ytd_reset_day", readonly=False  #
    )
    ytd_reset_month = fields.Integer(  #
        related="company_id.ytd_reset_month", readonly=False  #
    )
    payslip_generate_and_send_trigger = fields.Selection(  #
        related="company_id.payslip_generate_and_send_trigger", readonly=False  #
    )
    deferred_time_off_manager = fields.Many2one(  #
        related="company_id.deferred_time_off_manager", readonly=False  #
    )
    contract_expiration_notice_days = fields.Integer(  #
        related="company_id.contract_expiration_notice_days", readonly=False  #
    )
    work_permit_expiration_notice_days = fields.Integer(  #
        related="company_id.work_permit_expiration_notice_days", readonly=False  #
    )
    module_hr_payroll_account_iso20022 = fields.Boolean(  #
        string="SEPA Payments"
    )
