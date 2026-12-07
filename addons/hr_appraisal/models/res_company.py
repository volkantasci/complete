# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from dateutil.relativedelta import relativedelta
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError


class CompleteAppraisalCompany(models.Model):
    _inherit = "res.company"

    appraisal_plan = fields.Boolean("Appraisals Automation", default=True)
    assessment_note_ids = fields.One2many(
        "hr.appraisal.note", "company_id", string="Evaluation Scale"
    )
    appraisal_confirm_mail_template = fields.Many2one(
        "mail.template",
        "Confirmation Email Template",
        domain="[('model', '=', 'hr.appraisal')]",
    )
    duration_after_recruitment = fields.Integer(
        "Months After Recruitment", default=6, required=True
    )
    duration_first_appraisal = fields.Integer(
        "Months After First Appraisal", default=6, required=True
    )
    duration_next_appraisal = fields.Integer(
        "Recurring Appraisal Interval (Months)", default=12, required=True
    )

    _check_positive_appraisal_durations = models.Constraint(
        "CHECK(duration_after_recruitment > 0 "
        "AND duration_first_appraisal > 0 "
        "AND duration_next_appraisal > 0)",
        "Appraisal plan month intervals must all be greater than zero.",
    )

    @api.constrains(
        "duration_after_recruitment",
        "duration_first_appraisal",
        "duration_next_appraisal",
    )
    def _validate_appraisal_intervals(self) -> None:
        for comp in self:
            if (
                comp.duration_after_recruitment <= 0
                or comp.duration_first_appraisal <= 0
                or comp.duration_next_appraisal <= 0
            ):
                raise ValidationError(
                    self.env._("All appraisal plan month intervals must be positive integers.")
                )

    @api.model_create_multi
    def create(self, vals_list: list[dict]) -> CompleteAppraisalCompany:
        companies = super().create(vals_list)
        self.env["hr.appraisal.note"].sudo()._ensure_company_defaults(companies)
        default_tpl = self.env.ref(
            "hr_appraisal.mail_template_appraisal_confirmation", raise_if_not_found=False
        )
        if default_tpl:
            to_fill = companies.filtered(lambda c: not c.appraisal_confirm_mail_template)
            if to_fill:
                to_fill.sudo().write({"appraisal_confirm_mail_template": default_tpl.id})
        return companies

    @api.model
    def _run_employee_appraisal_plans(self) -> None:
        """Daily scheduled job launching Ongoing appraisals for due active employees."""
        today = fields.Date.context_today(self)
        advance_days = self.env["ir.config_parameter"].sudo().get_int(
            "hr_appraisal.appraisal_create_in_advance_days", 8
        )
        enabled_companies = self.sudo().search([("appraisal_plan", "=", True)])
        if not enabled_companies:
            return
        due_employees = self.env["hr.employee"].sudo().search([
            ("active", "=", True),
            ("company_id", "in", enabled_companies.ids),
            ("next_appraisal_date", "!=", False),
            ("next_appraisal_date", "<=", today),
        ])
        todo_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        appraisal_model = self.env["hr.appraisal"].sudo().with_context(from_cron=True)
        for emp in due_employees:
            has_open = appraisal_model.search_count([
                ("employee_id", "=", emp.id),
                ("state", "in", ["1_new", "2_pending"]),
            ])
            if has_open:
                emp.write({"next_appraisal_date": False})
                continue
            target_date = emp.next_appraisal_date + relativedelta(days=advance_days)
            mgr_cmd = [Command.set([emp.parent_id.id])] if emp.parent_id else []
            done_count = appraisal_model.search_count([
                ("employee_id", "=", emp.id),
                ("state", "=", "3_done"),
            ])
            appraisal = appraisal_model.create({
                "employee_id": emp.id,
                "manager_ids": mgr_cmd,
                "date_close": target_date,
                "department_id": emp.department_id.id,
                "job_id": emp.job_id.id,
            })
            appraisal.action_confirm()
            comp = emp.company_id
            interval_months = (
                comp.duration_after_recruitment
                if done_count == 0
                else (
                    comp.duration_first_appraisal
                    if done_count == 1
                    else comp.duration_next_appraisal
                )
            )
            if emp.user_id:
                appraisal.activity_schedule(
                    activity_type_id=todo_type.id if todo_type else False,
                    summary=self.env._(
                        "Complete your %s-month performance self-evaluation",
                        interval_months,
                    ),
                    user_id=emp.user_id.id,
                    date_deadline=target_date,
                )
            for mgr in appraisal.manager_ids:
                if mgr.user_id:
                    appraisal.activity_schedule(
                        activity_type_id=todo_type.id if todo_type else False,
                        summary=self.env._(
                            "Complete %s-month appraisal feedback for %s",
                            interval_months,
                            emp.name,
                        ),
                        user_id=mgr.user_id.id,
                        date_deadline=target_date,
                    )
            emp.write({
                "last_appraisal_id": appraisal.id,
                "next_appraisal_date": False,
            })


class CompleteAppraisalSettings(models.TransientModel):
    _inherit = "res.config.settings"

    appraisal_plan = fields.Boolean(
        related="company_id.appraisal_plan", readonly=False
    )
    assessment_note_ids = fields.One2many(
        related="company_id.assessment_note_ids", readonly=False
    )
    duration_after_recruitment = fields.Integer(
        related="company_id.duration_after_recruitment", readonly=False
    )
    duration_first_appraisal = fields.Integer(
        related="company_id.duration_first_appraisal", readonly=False
    )
    duration_next_appraisal = fields.Integer(
        related="company_id.duration_next_appraisal", readonly=False
    )
    module_hr_appraisal_survey = fields.Boolean(
        "360 Feedback",
        help="Optional peer survey integration (not included in core Appraisals).",
    )
