# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from dateutil.relativedelta import relativedelta
from odoo import Command, api, fields, models

MANAGER_MODES: list[tuple[str, str]] = [
    ("employee_manager", "Employee's Manager"),
    ("person", "Other"),
]


class CompleteAppraisalCampaignWizard(models.TransientModel):
    _name = "hr.appraisal.campaign.wizard"
    _description = "Launch Appraisal Campaign"
    _inherit = ["hr.mixin"]

    def _default_campaign_template(self) -> models.Model:
        return self.env["hr.appraisal.template"].sudo().search(
            [("company_id", "in", [self.env.company.id, False])],
            order="sequence, id",
            limit=1,
        )

    employee_ids = fields.Many2many(
        "hr.employee",
        "hr_appraisal_campaign_emp_rel",
        "wizard_id",
        "employee_id",
        string="Employees",
        domain="[('id', 'in', employee_autocomplete_ids)]",
    )
    employee_autocomplete_ids = fields.Many2many(
        "hr.employee",
        compute="_eval_campaign_autocomplete",
        string="Eligible Employees",
    )
    company_id = fields.Many2one(
        "res.company", "Company", default=lambda self: self.env.company, required=True
    )
    manager = fields.Selection(
        MANAGER_MODES,
        "Manager",
        default="employee_manager",
        required=True,
        help="Assign each employee's direct manager automatically or pick custom appraisers.",
    )
    manager_ids = fields.Many2many(
        "hr.employee",
        "hr_appraisal_campaign_mgr_rel",
        "wizard_id",
        "manager_id",
        string="Custom Appraisers",
        domain="[('active', '=', True), ('company_id', '=', company_id)]",
    )
    appraisal_template_id = fields.Many2one(
        "hr.appraisal.template",
        "Appraisal Template",
        required=True,
        default=_default_campaign_template,
        domain="[('company_id', 'in', [company_id, False])]",
    )
    appraisal_date = fields.Date(
        "Appraisal Date",
        required=True,
        default=lambda self: fields.Date.context_today(self) + relativedelta(months=1),
    )
    warning = fields.Char("Warning", compute="_eval_campaign_warnings")

    @api.depends_context("uid", "allowed_company_ids")
    def _eval_campaign_autocomplete(self) -> None:
        allowed = self.env.user.get_employee_autocomplete_ids()
        for wiz in self:
            wiz.employee_autocomplete_ids = allowed

    def _resolve_target_employees(self) -> models.Model:
        self.ensure_one()
        if self.employee_ids:
            return self.employee_ids.sudo()
        return self.env.user.get_employee_autocomplete_ids().filtered(
            lambda e: e.company_id == self.company_id
        )

    def _resolve_managers_for(self, emp: models.Model) -> models.Model:
        if self.manager == "person":
            return self.manager_ids.sudo().filtered(lambda m: m.id != emp.id)
        if emp.parent_id and emp.parent_id.id != emp.id:
            return emp.parent_id
        return self.env["hr.employee"]

    @api.depends("employee_ids", "manager", "manager_ids", "appraisal_date", "company_id")
    def _eval_campaign_warnings(self) -> None:
        appraisal_su = self.env["hr.appraisal"].sudo()
        for wiz in self:
            targets = wiz._resolve_target_employees().sorted("name")
            missing_mgr: list[str] = []
            duplicates: list[str] = []
            existing_on_date = (
                appraisal_su.search([
                    ("employee_id", "in", targets.ids),
                    ("date_close", "=", wiz.appraisal_date),
                    ("active", "=", True),
                ])
                if targets and wiz.appraisal_date
                else appraisal_su
            )
            by_emp: dict[int, models.Model] = {}
            for app in existing_on_date:
                by_emp.setdefault(app.employee_id.id, appraisal_su)
                by_emp[app.employee_id.id] |= app
            for emp in targets:
                mgrs = wiz._resolve_managers_for(emp)
                if not mgrs:
                    missing_mgr.append(emp.name)
                    continue
                target_set = set(mgrs.ids)
                if any(
                    set(a.manager_ids.ids) == target_set
                    for a in by_emp.get(emp.id, appraisal_su)
                ):
                    duplicates.append(emp.name)
            lines: list[str] = []
            if missing_mgr:
                lines.append(
                    self.env._(
                        "- Skipped because no manager is assigned: %s.",
                        ", ".join(missing_mgr),
                    )
                )
            if duplicates:
                lines.append(
                    self.env._(
                        "- Existing appraisals on %s will be reused without duplicating: %s.",
                        fields.Date.to_string(wiz.appraisal_date),
                        ", ".join(duplicates),
                    )
                )
            wiz.warning = "\n".join(lines) if lines else False

    def action_generate_appraisals(self) -> dict:
        self.ensure_one()
        targets = self._resolve_target_employees()
        appraisal_su = self.env["hr.appraisal"].sudo()
        result_ids: list[int] = []
        uid = self.env.uid
        for emp in targets:
            mgrs = self._resolve_managers_for(emp)
            if not mgrs:
                continue
            target_set = set(mgrs.ids)
            existing = appraisal_su.search([
                ("employee_id", "=", emp.id),
                ("date_close", "=", self.appraisal_date),
                ("active", "=", True),
            ]).filtered(lambda a, ts=target_set: set(a.manager_ids.ids) == ts)[:1]
            if existing:
                result_ids.append(existing.id)
                continue
            created = appraisal_su.create({
                "employee_id": emp.id,
                "manager_ids": [Command.set(mgrs.ids)],
                "appraisal_template_id": self.appraisal_template_id.id,
                "date_close": self.appraisal_date,
                "department_id": emp.department_id.id,
                "job_id": emp.job_id.id,
            })
            if emp.user_id.id != uid:
                created.action_confirm()
            result_ids.append(created.id)
        action = self.env["ir.actions.actions"]._for_xml_id("hr_appraisal.action_hr_appraisal")
        action["domain"] = [("id", "in", result_ids)]
        return action
