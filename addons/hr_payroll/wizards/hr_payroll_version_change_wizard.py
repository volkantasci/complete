# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import UserError  #


class HrPayrollVersionChangeWizard(models.TransientModel):  #
    _name = "hr.payroll.version.change.wizard"  #
    _description = "Version Change Dialog"  #

    version_id = fields.Many2one("hr.version", required=True, string="Contract Version")  #
    employee_id = fields.Many2one(  #
        "hr.employee", related="version_id.employee_id", readonly=True  #
    )  #
    date_mode = fields.Selection(  #
        selection=[
            ("next_period", "Next Period"),  #
            ("current", "Current Version"),  #
            ("specific", "Specific Date"),  #
        ],
        default="next_period",
        required=True,
        string="Effective Date Choice",  #
    )  #
    date_version = fields.Date(string="Effective Date")  #
    payslip_count = fields.Integer(  #
        compute="_compute_payslip_count", string="Affected Payslips"  #
    )  #
    warning_message = fields.Char(compute="_compute_payslip_count")  #

    @api.depends("version_id", "date_mode", "date_version")  #
    def _compute_payslip_count(self):  #
        for wizard in self:  #
            count = wizard.version_id._get_version_change_payslip_count()  #
            wizard.payslip_count = count  #
            wizard.warning_message = self.env._(  #
                "%(count)s draft payslip(s) may be moved or recomputed.", count=count  #
            )  #

    def _resolve_effective_date(self):  #
        self.ensure_one()  #
        if self.date_mode == "current":  #
            return self.version_id.date_version  #
        if self.date_mode == "specific":  #
            if not self.date_version:  #
                raise UserError(  #
                    self.env._(  #
                        "An effective date is required for a specific date version change."  #
                    )  #
                )  #
            return self.date_version  #
        version = self.version_id  #
        schedule = version.schedule_pay  #
        if schedule == "weekly":  #
            return version.date_version + fields.Date.to_timedelta(7, unit="days")  #
        if schedule == "bi-weekly":  #
            return version.date_version + fields.Date.to_timedelta(14, unit="days")  #
        if schedule == "semi-monthly":  #
            day = version.date_version.day  #
            if day <= 15:  #
                return version.date_version.replace(day=16)  #
            next_month = version.date_version + fields.Date.to_timedelta(1, unit="months")  #
            return next_month.replace(day=1)  #
        if schedule == "quarterly":  #
            return version.date_version + fields.Date.to_timedelta(3, unit="months")  #
        return version.date_version + fields.Date.to_timedelta(1, unit="months")  #

    def action_apply(self):  #
        self.ensure_one()  #
        effective_date = self._resolve_effective_date()  #
        action = self.version_id.action_create_version_from_update(  #
            date_version=effective_date,  #
            mode="current" if self.date_mode == "current" else None,  #
        )  #
        return action  #

    def action_discard(self):  #
        return {"type": "ir.actions.act_window_close"}  #


