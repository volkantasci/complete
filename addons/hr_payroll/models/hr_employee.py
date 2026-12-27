# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models  #
from odoo.exceptions import UserError  #

_PAYROLL_GROUP = "hr_payroll.group_hr_payroll_user"  #


class HrEmployee(models.Model):  #
    _inherit = "hr.employee"

    slip_ids = fields.One2many(
        "hr.payslip", "employee_id", string="Payslips", groups=_PAYROLL_GROUP  #
    )
    payslip_count = fields.Integer(  #
        compute="_compute_payslip_count", string="Payslip Count", groups=_PAYROLL_GROUP  #
    )
    registration_number = fields.Char(  #
        string="Registration Number",
        copy=False,
        groups="hr.group_hr_user",
    )
    salary_attachment_ids = fields.One2many(  #
        "hr.salary.attachment",
        "employee_id",
        string="Payslip Adjustments",
        groups=_PAYROLL_GROUP,
    )
    salary_attachment_count = fields.Integer(  #
        compute="_compute_salary_attachment_count",  #
        string="Payslip Adjustment Count",  #
        groups=_PAYROLL_GROUP,
    )
    monthly_running_attachments = fields.Integer(  #
        compute="_compute_monthly_running_attachments",  #
        string="Running Monthly Adjustments",  #
        groups=_PAYROLL_GROUP,
    )
    review_state = fields.Selection(  #
        selection=[
            ("1_reviewed", "Reviewed"),
            ("2_to_review", "To Review"),
            ("3_anomaly", "Anomaly"),
        ],
        string="Review State",
        default="2_to_review",
        groups=_PAYROLL_GROUP,
    )
    date_to_review = fields.Date(string="Date To Review", groups=_PAYROLL_GROUP)  #
    external_code = fields.Char(string="External Code", groups=_PAYROLL_GROUP)  #
    off_cycle_invisible = fields.Boolean(  #
        string="Off-Cycle Invisible", default=False, groups=_PAYROLL_GROUP  #
    )
    payroll_currency_id = fields.Many2one(  #
        "res.currency",
        related="company_id.currency_id",  #
        string="Payroll Currency",
        groups=_PAYROLL_GROUP,
    )
    schedule_pay = fields.Selection(  #
        related="version_id.schedule_pay", string="Scheduled Pay", groups=_PAYROLL_GROUP  #
    )
    wage = fields.Monetary(
        related="version_id.wage",
        string="Wage",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    wage_type = fields.Selection(
        related="version_id.wage_type", string="Wage Type", groups=_PAYROLL_GROUP  #
    )
    hourly_wage = fields.Monetary(  #
        related="version_id.hourly_wage",  #
        string="Hourly Wage",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    work_time_rate = fields.Float(  #
        related="version_id.work_time_rate", string="Work Time Rate", groups=_PAYROLL_GROUP  #
    )
    disabled = fields.Boolean(
        related="version_id.disabled", string="Disabled", groups=_PAYROLL_GROUP  #
    )
    structure_type_id = fields.Many2one(  #
        related="version_id.structure_type_id",  #
        string="Structure Type",
        groups=_PAYROLL_GROUP,
    )
    structure_id = fields.Many2one(  #
        related="version_id.structure_id",  #
        string="Pay Structure",
        groups=_PAYROLL_GROUP,
    )
    payroll_properties = fields.Json(  #
        compute="_compute_payroll_properties",  #
        string="Payroll Properties",
        groups=_PAYROLL_GROUP,
    )
    final_yearly_costs = fields.Monetary(  #
        related="version_id.final_yearly_costs",  #
        string="Final Yearly Costs",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    payroll_employee_search = fields.Char(  #
        compute="_compute_payroll_employee_search",  #
        search="_search_payroll_employee_search",  #
        string="Employee (Payroll)",  #
        groups=_PAYROLL_GROUP,  #
    )
    issues = fields.Json(
        related="version_id.issues", string="Payroll Issues", groups=_PAYROLL_GROUP  #
    )

    _registration_number_uniq = models.UniqueIndex(  #
        "(registration_number, company_id) WHERE (registration_number IS NOT NULL)",  #
        "An employee registration number must be unique per company.",  #
    )

    @api.depends("slip_ids")
    def _compute_payslip_count(self):  #
        for employee in self:
            employee.payslip_count = len(employee.slip_ids)  #

    @api.depends("salary_attachment_ids")  #
    def _compute_salary_attachment_count(self):  #
        for employee in self:
            employee.salary_attachment_count = len(employee.salary_attachment_ids)  #

    @api.depends("salary_attachment_ids.state", "salary_attachment_ids.is_recurring")  #
    def _compute_monthly_running_attachments(self):  #
        for employee in self:
            attachments = employee.salary_attachment_ids.filtered(  #
                lambda attachment: attachment.state == "1_open"  #
                and attachment.is_recurring
            )
            employee.monthly_running_attachments = len(attachments)  #

    @api.depends("version_id", "version_id.payroll_properties")  #
    def _compute_payroll_properties(self):  #
        for employee in self:
            version = employee.version_id
            employee.payroll_properties = version.payroll_properties if version else {}  #

    def _compute_payroll_employee_search(self):  #
        for employee in self:  #
            employee.payroll_employee_search = " ".join(  #
                filter(None, [employee.name, employee.registration_number,  #
                              employee.external_code, employee.work_email])  #
            )  #

    @api.model
    def _search_payroll_employee_search(self, operator, value):  #
        if operator not in ("ilike", "like", "=like", "=ilike"):  #
            operator = "ilike"  #
        return ["|", "|", "|", ("name", operator, value),  #
                ("registration_number", operator, value),  #
                ("external_code", operator, value),  #
                ("work_email", operator, value)]  #

    def action_open_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("employee_id", "=", self.id)],  #
            "context": {"default_employee_id": self.id},  #
        }

    def action_open_salary_attachments(self):  #
        self.ensure_one()
        context = {"default_employee_id": self.id}  #
        if self.structure_type_id:  #
            context["default_structure_type_id"] = self.structure_type_id.id  #
            context["allowed_structure_type_ids"] = [self.structure_type_id.id]  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslip Adjustments"),  #
            "res_model": "hr.salary.attachment",  #
            "view_mode": "list,form",
            "domain": [("employee_id", "=", self.id)],  #
            "context": context,
        }

    def _get_version_data_for_contracts(self):  #
        """Active versions with contract dates for draft payslip version moves."""  #
        self.ensure_one()
        return self.version_ids.filtered(lambda v: v.active)  #

    def _update_draft_payslips_version(self, refresh_versions=None):  #
        """R-W3: move and refresh unedited draft payslips.

        Unedited drafts whose version no longer covers their period move to the
        covering version and are refreshed. Drafts already on a version whose
        recompute-relevant fields were just written (calendar, holidays, wage,
        contract dates, ...) are refreshed in place. Hand-edited drafts
        (edited flag) are left alone.
        """
        # Payroll-side effects must not break contract edits by HR users who
        # have no payroll rights; those users keep the standard HR flow.
        if not (
            self.env.su
            or self.env.user.has_group("hr_payroll.group_hr_payroll_user")
        ):  #
            return True  #
        refresh_ids = set(refresh_versions.ids) if refresh_versions else set()  #
        for employee in self:  #
            versions = employee._get_version_data_for_contracts()  #
            if not versions and not refresh_ids:  #
                continue
            drafts = self.env["hr.payslip"].sudo().search([  #
                ("employee_id", "=", employee.id),  #
                ("state", "=", "draft"),  #
                ("edited", "=", False),  #
            ])
            to_compute = self.env["hr.payslip"]  #
            for slip in drafts:  #
                current = slip.version_id  #
                covering = versions.filtered(  #
                    lambda v, d_from=slip.date_from, d_to=slip.date_to:  #
                    v._covers_period(d_from, d_to)  #
                ).sorted("date_version", reverse=True)[:1]
                if covering and covering != current:  #
                    slip.write({"version_id": covering.id})  #
                    to_compute |= slip  #
                elif not covering and current:  #
                    to_compute |= slip  #
                elif current and current.id in refresh_ids:  #
                    to_compute |= slip  #
            if to_compute:  #
                self.env.flush_all()  #
                versions.invalidate_recordset()  #
                to_compute.invalidate_recordset()  #
            for slip in to_compute:  #
                if slip.version_id:  #
                    slip._sync_worked_days()  #
                    slip.compute_sheet()  #
            if to_compute:  #
                self.env["hr.payslip.run"]._recompute_version_from_employee(employee)  #
        return True

    def create_version(self, values):  #
        """W3: create a version then join overlapping previous-contract pay runs."""
        self.ensure_one()
        version = super().create_version(values)  #
        self._join_pay_runs_for_new_version(version)  #
        self._update_draft_payslips_version()  #
        return version

    def _join_pay_runs_for_new_version(self, version):  #
        """Join previous-contract pay runs overlapping the new contract."""
        self.ensure_one()
        # Payroll-side effects must not break contract edits by HR users who
        # have no payroll rights; those users keep the standard HR flow.
        if not (
            self.env.su
            or self.env.user.has_group("hr_payroll.group_hr_payroll_user")
        ):  #
            return True  #
        if not version or not version.date_version:  #
            return True
        previous_versions = self.version_ids.filtered(  #
            lambda v: v != version and v.active  #
            and v.structure_type_id == version.structure_type_id  #
        )
        if not previous_versions:  #
            return True
        end_date = version.contract_date_end  #
        new_start = version.contract_date_start or version.date_version  #
        runs = self.env["hr.payslip.run"].search([  #
            ("structure_id", "in", version.structure_type_id.struct_ids.ids),  #
        ])
        for run in runs:  #
            if run.date_end and run.date_end < new_start:  #
                continue
            if end_date and run.date_start and run.date_start > end_date:  #
                continue
            slips = run.slip_ids.filtered(lambda s: s.employee_id == self)  #
            if not slips:  #
                continue
            if slips.filtered(lambda s: s.origin_payslip_id or s.is_correction_payslip):  #
                continue
            run_versions = {s.version_id.id for s in slips}  #
            if run_versions & set(previous_versions.ids):  #
                run.write({"version_ids": [Command.link(version.id)]})  #
            starts_at_run = (  #
                version.date_version  #
                and run.date_start  #
                and version.date_version <= run.date_start  #
                and (not end_date or run.date_start <= end_date)  #
            )
            if starts_at_run:  #
                old_slips = slips.filtered(  #
                    lambda s: s.version_id in previous_versions  #
                )  #
                if old_slips and all(  #
                    s.state == "draft" and not s.edited for s in old_slips  #
                ):  #
                    old_slips.write({"version_id": version.id})  #
                    # R-W3: flush the new version and moved drafts so the  #
                    # recomputation reads the new wage, then refresh lines.  #
                    self.env.flush_all()  #
                    version.invalidate_recordset()  #
                    old_slips.invalidate_recordset()  #
                    for slip in old_slips:  #
                        slip._sync_worked_days()  #
                    old_slips.compute_sheet()  #
        return True

    def action_open_version_change_dialog(self):  #
        """R45: open the version-change dialog for the current contract version."""
        self.ensure_one()  #
        version = self.version_id or self.version_ids.filtered("active")[:1]  #
        if not version:  #
            raise UserError(  #
                self.env._("This employee has no contract version to update.")  #
            )  #
        return version.action_open_version_change_dialog()  #
