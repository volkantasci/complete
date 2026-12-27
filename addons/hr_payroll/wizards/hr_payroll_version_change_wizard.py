# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta  #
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
            count = wizard.version_id._get_version_change_payslip_count(  #
                wizard._resolve_next_period_date() if wizard.date_mode == "next_period" else None  #
            )  #
            wizard.payslip_count = count  #
            wizard.warning_message = self.env._(  #
                "%(count)s draft payslip(s) may be moved or recomputed.", count=count  #
            )  #

    def _resolve_next_period_date(self):  #
        """Return the first day of the period after the current contract period."""
        self.ensure_one()  #
        version = self.version_id  #
        base = version.date_version or fields.Date.context_today(self)  #
        schedule = version.schedule_pay  #
        if schedule == "weekly":  #
            return base + relativedelta(weeks=1)  #
        if schedule == "bi-weekly":  #
            return base + relativedelta(weeks=2)  #
        if schedule == "semi-monthly":  #
            if base.day <= 15:  #
                return base.replace(day=16)  #
            return (base + relativedelta(months=1)).replace(day=1)  #
        if schedule == "quarterly":  #
            return base + relativedelta(months=3)  #
        if schedule == "yearly":  #
            return base + relativedelta(years=1)  #
        return base + relativedelta(months=1)  #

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
        return self._resolve_next_period_date()  #

    def action_apply(self):  #
        self.ensure_one()  #
        effective_date = self._resolve_effective_date()  #
        return self.version_id.action_create_version_from_update(  #
            date_version=effective_date,  #
            mode="current" if self.date_mode == "current" else None,  #
        )  #

    def action_discard(self):  #
        return {"type": "ir.actions.act_window_close"}  #
