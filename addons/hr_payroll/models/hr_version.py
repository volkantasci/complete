# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import UserError, ValidationError  #


class HrVersion(models.Model):  #
    _inherit = "hr.version"

    structure_type_id = fields.Many2one(  #
        "hr.payroll.structure.type",
        string="Structure Type",
        index=True,
        ondelete="restrict",
    )
    employee_type_id = fields.Many2one(  #
        "hr.employee.type", string="Employee Type", index=True  #
    )
    company_currency_id = fields.Many2one(  #
        "res.currency", related="company_id.currency_id", string="Currency"  #
    )
    structure_id = fields.Many2one(  #
        "hr.payroll.structure",
        related="structure_type_id.default_struct_id",  #
        store=True,
        readonly=True,
        string="Pay Structure",
    )
    schedule_pay = fields.Selection(  #
        related="structure_type_id.default_schedule_pay",  #
        store=True,
        readonly=True,
        string="Scheduled Pay",
    )
    wage_type = fields.Selection(
        related="structure_type_id.wage_type",  #
        store=True,
        readonly=True,
        string="Wage Type",
    )
    hourly_wage = fields.Monetary(  #
        string="Hourly Wage",
        compute="_compute_hourly_wage",  #
        store=True,
        readonly=False,
        currency_field="company_currency_id",  #
    )
    payslips_count = fields.Integer(  #
        compute="_compute_payslips_count", string="Payslip Count"  #
    )
    work_time_rate = fields.Float(  #
        string="Work Time Rate", compute="_compute_work_time_rate", store=True  #
    )
    is_non_resident = fields.Boolean(string="Non Resident", default=False)  #
    disabled = fields.Boolean(string="Disabled", default=False)  #
    issues = fields.Json(string="Issues", default=list)  #
    holidays = fields.Float(string="Holidays", default=0.0)  #
    final_yearly_costs = fields.Monetary(  #
        string="Final Yearly Costs",
        compute="_compute_final_yearly_costs",  #
        inverse="_inverse_final_yearly_costs",  #
        store=True,
        readonly=False,
        currency_field="company_currency_id",  #
    )
    payslip_run_ids = fields.Many2many(  #
        "hr.payslip.run",
        "hr_payroll_payslip_run_version_rel",  #
        "version_id",
        "payslip_run_id",
        string="Pay Runs",
        copy=False,  #
    )
    payroll_config_id = fields.Many2one(  #
        "payroll.config.settings",
        string="Payroll Configuration",  #
        compute="_compute_payroll_config_id",  #
        store=True,
    )
    payroll_properties = fields.Properties(  #
        string="Payroll Properties",
        definition="structure_id.version_properties_definition",  #
        precompute=False,
    )

    _hourly_wage_positive = models.Constraint(  #
        "CHECK (hourly_wage >= 0)",
        "The hourly wage cannot be negative.",  #
    )

    def _get_working_hours_per_month(self):  #
        self.ensure_one()
        calendar = getattr(self, "resource_calendar_id", False)  #
        if calendar:
            hours_per_month = getattr(calendar, "hours_per_month", 0.0)  #
            if hours_per_month:
                return hours_per_month
            hours_per_week = getattr(calendar, "hours_per_week", 0.0)  #
            if hours_per_week:
                return hours_per_week * 52.0 / 12.0  #
        return 160.0

    @api.depends("wage", "resource_calendar_id", "resource_calendar_id.hours_per_week")  #
    def _compute_hourly_wage(self):  #
        for version in self:
            hours = version._get_working_hours_per_month() or 160.0  #
            version.hourly_wage = (version.wage or 0.0) / hours  #

    @api.depends("resource_calendar_id", "resource_calendar_id.hours_per_week")  #
    def _compute_work_time_rate(self):  #
        for version in self:
            calendar = getattr(version, "resource_calendar_id", False)  #
            hours_per_week = getattr(calendar, "hours_per_week", 0.0) if calendar else 0.0  #
            version.work_time_rate = (
                hours_per_week / 40.0 * 100.0 if hours_per_week else 100.0  #
            )

    @api.depends("wage", "hourly_wage", "wage_type", "resource_calendar_id")  #
    def _compute_final_yearly_costs(self):  #
        for version in self:
            if version.wage_type == "hourly":  #
                hours = version._get_working_hours_per_month()  #
                version.final_yearly_costs = (  #
                    (version.hourly_wage or 0.0) * hours * 12.0  #
                )
            else:
                version.final_yearly_costs = (version.wage or 0.0) * 12.0  #

    def _inverse_final_yearly_costs(self):  #
        for version in self:
            if version.wage_type == "hourly":  #
                hours = version._get_working_hours_per_month()  #
                version.hourly_wage = (
                    (version.final_yearly_costs or 0.0) / (hours * 12.0)  #
                    if hours else 0.0
                )
            else:
                version.wage = (version.final_yearly_costs or 0.0) / 12.0  #

    def _compute_payslips_count(self):  #
        Payslip = self.env["hr.payslip"]  #
        for version in self:
            version.payslips_count = Payslip.search_count([  #
                ("version_id", "=", version.id)  #
            ])

    @api.depends("company_id", "date_version", "contract_date_start")  #
    def _compute_payroll_config_id(self):  #
        Config = self.env["payroll.config.settings"]  #
        for version in self:
            if not version.company_id:
                version.payroll_config_id = False  #
                continue
            target_date = (
                getattr(version, "contract_date_start", False)  #
                or getattr(version, "date_version", False)  #
                or fields.Date.context_today(version)  #
            )
            config = Config.search([
                ("company_id", "=", version.company_id.id),  #
                "|",
                ("date_version", "=", False),
                ("date_version", "<=", target_date),  #
            ], order="date_version desc", limit=1)  #
            version.payroll_config_id = config  #
    _RECOMPUTE_PAYSLIP_FIELDS = (  #
        "holidays", "resource_calendar_id", "contract_date_start",  #
        "contract_date_end", "date_version", "active",  #
        "wage", "hourly_wage", "wage_type", "structure_type_id",  #
    )

    @api.model
    def _get_contract_in_effect_today_domain(self):  #
        today = fields.Date.context_today(self)  #
        return [  #
            ("contract_date_start", "<=", today),  #
            "|",
            ("contract_date_end", "=", False),  #
            ("contract_date_end", ">=", today),  #
        ]

    def _get_fields_that_recompute_payslip(self):  #
        """Hook: fields whose change recomputes unedited draft payslips."""
        return list(self._RECOMPUTE_PAYSLIP_FIELDS)  #

    def has_attendance_worked_time(self):  #
        """R22: true when worked time is driven by recorded attendance."""
        self.ensure_one()
        return bool(getattr(self, "attendance_based", False))  #

    def _covers_period(self, date_from, date_to):  #
        self.ensure_one()
        if self.contract_date_start and date_from and self.contract_date_start > date_from:  #
            return False
        if self.contract_date_end and date_to and self.contract_date_end < date_to:  #
            return False
        if self.date_version and date_from and self.date_version > date_from:  #
            return False
        return True

    def _get_covering_version(self, date_from, date_to):  #
        self.ensure_one()
        if not self.employee_id:  #
            return self.env["hr.version"]  #
        versions = self.employee_id.version_ids.filtered(  #
            lambda v: v.active and v._covers_period(date_from, date_to)  #
        )
        if not versions:  #
            versions = self.employee_id.version_ids.filtered(  #
                lambda v: v.active and not v.contract_date_start  #
                and (not v.date_version or not date_from or v.date_version <= date_from)  #
            )
        return versions.sorted("date_version", reverse=True)[:1]  #

    def _check_validated_payslips_archive(self):  #
        self.ensure_one()
        if self.active:  #
            return True
        validated = self.env["hr.payslip"].sudo().search_count([  #
            ("version_id", "=", self.id),  #
            ("state", "in", ("validated", "paid")),  #
        ])
        if validated:  #
            raise ValidationError(
                self.env._(
                    "Contract version '%(name)s' cannot be archived because validated "  #
                    "payslips exist for it.",  #
                    name=self.display_name,  #
                )
            )
        return True

    @api.model_create_multi
    def create(self, vals_list):  #
        versions = super().create(vals_list)  #
        if not self.env.context.get("skip_draft_payslip_version_update"):  #
            versions.mapped("employee_id")._update_draft_payslips_version(  #
                refresh_versions=versions  #
            )  #
        return versions

    def write(self, vals):  #
        recompute_fields = set(self._get_fields_that_recompute_payslip())  #
        touches_dates = bool(recompute_fields & set(vals))  #
        if vals.get("active") is False:  #
            self._check_validated_payslips_archive()  #
        result = super().write(vals)  #
        if touches_dates and not self.env.context.get("skip_draft_payslip_version_update"):  #
            self.mapped("employee_id")._update_draft_payslips_version(  #
                refresh_versions=self  #
            )  #
            self.env["hr.payslip.run"]._recompute_version_from_employee(  #
                self.mapped("employee_id")  #
            )
        return result

    def action_create_version_from_update(self, date_version=None, mode=None, values=None):  #
        """R45: create or correct a version from an update flow."""
        self.ensure_one()
        if not date_version:  #
            raise UserError(
                self.env._(
                    "An effective date is required to create or update the contract version."  #
                )
            )
        date_version = fields.Date.to_date(date_version)  #
        employee = self.employee_id  #
        if not employee:  #
            raise UserError(
                self.env._("The contract version is not linked to an employee.")  #
            )
        existing = employee.version_ids.filtered(  #
            lambda v: v.active and v.date_version == date_version  #
        )[:1]
        write_values = dict(values or {})  #
        if mode == "current":  #
            target = self  #
            target.write(write_values)  #
        elif existing:  #
            target = existing  #
            existing.write(write_values)  #
        else:  #
            create_values = {"date_version": date_version}  #
            create_values.update(write_values)  #
            target = employee.create_version(create_values)  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Contract Version"),  #
            "res_model": "hr.version",
            "res_id": target.id,  #
            "view_mode": "form",
            "target": "current",  #
        }

    def _get_version_change_payslip_count(self, date_version=None):  #
        self.ensure_one()
        employee = self.employee_id  #
        if not employee:  #
            return 0
        return self.env["hr.payslip"].search_count([  #
            ("employee_id", "=", employee.id),  #
            ("state", "=", "draft"),  #
        ])

    def action_open_version_change_dialog(self):  #
        self.ensure_one()  #
        return {  #
            "type": "ir.actions.act_window",  #
            "name": self.env._("Change Contract Version"),  #
            "res_model": "hr.payroll.version.change.wizard",  #
            "view_mode": "form",  #
            "target": "new",  #
            "context": {"default_version_id": self.id},  #
        }  #

