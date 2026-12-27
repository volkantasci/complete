# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
import uuid
from datetime import timedelta

from markupsafe import Markup
from odoo import (
    Command,
)
from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import html_sanitize

_METRIC_RESUME_CODES = {"gross", "net", "benefits", "employer_cost"}


class SalaryOfferRecord(odoo_models.Model):
    _name = "hr.contract.salary.offer"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Salary Offer"
    _order = "offer_create_date desc, id desc"

    _check_dates_validity = odoo_models.Constraint(
        "CHECK(contract_end_date IS NULL OR contract_end_date >= contract_start_date)",
        "The contract end date must be absent or later than the contract start date.",
    )

    display_name = odoo_fields.Char(
        string='Offer',
        compute="_compute_display_name",
        store=True,
        tracking=True,
    )
    company_id = odoo_fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = odoo_fields.Many2one(
        "res.currency",
        string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    contract_template_id = odoo_fields.Many2one(
        "hr.version",
        string='Contract Template',
    )
    sign_template_id = odoo_fields.Many2one(
        "sign.template",
        string='Sign Template',
    )
    sign_template_signatories_ids = odoo_fields.One2many(
        "hr.contract.signatory",
        "offer_id",
        string='Signatories',
    )
    state = odoo_fields.Selection(
        selection=[
            ("open", "In Progress"),
            ("half_signed", "Partially Signed"),
            ("full_signed", "Fully Signed"),
            ("expired", "Expired"),
            ("refused", "Refused"),
            ("cancelled", "Cancelled"),
        ],
        default="open",
        tracking=True,
        index=True,
    )
    refusal_reason = odoo_fields.Many2one(
        "hr.contract.salary.offer.refusal.reason",
        string='Refusal Reason',
    )
    offer_create_date = odoo_fields.Datetime(
        default=odoo_fields.Datetime.now,
        index=True,
    )
    refusal_date = odoo_fields.Datetime(
        string='Refusal Date',
    )
    sign_request_ids = odoo_fields.Many2many(
        "sign.request",
        string='Signature Requests',
        copy=False,
    )
    employee_version_id = odoo_fields.Many2one(
        "hr.version",
        string='Proposed Contract',
        copy=False,
    )
    employee_id = odoo_fields.Many2one(
        "hr.employee",
        string='Employee',
        index=True,
    )
    applicant_id = odoo_fields.Many2one(
        "hr.applicant",
        string='Applicant',
        index=True,
    )
    applicant_name = odoo_fields.Char(
        string='Applicant Name',
        related="applicant_id.partner_name",
        store=True,
    )
    final_yearly_costs = odoo_fields.Monetary(
        string='Employer Budget',
    )
    budget_type = odoo_fields.Selection(
        selection=[
            ("monthly_gross", "Monthly Gross"),
            ("yearly_employer", "Yearly Employer Cost"),
            ("monthly_net", "Monthly Net"),
        ],
        default="monthly_gross",
    )
    job_title = odoo_fields.Char(string='Job Title')
    employee_job_id = odoo_fields.Many2one(
        "hr.job",
        string='Job',
    )
    department_id = odoo_fields.Many2one(
        "hr.department",
        string='Department',
    )
    contract_start_date = odoo_fields.Date(
        string='Contract Start Date',
        required=True,
        tracking=True,
    )
    contract_end_date = odoo_fields.Date(
        string='Contract End Date',
        tracking=True,
    )
    access_token = odoo_fields.Char(
        string='Access Token',
        compute="_compute_access_token",
        store=True,
        index=True,
        copy=False,
    )
    validity_days_count = odoo_fields.Integer(
        string='Offer Validity (Days)',
        compute="_compute_validity_days_count",
        inverse="_inverse_validity_days_count",
        store=True,
    )
    offer_end_date = odoo_fields.Date(
        string='Offer Expiration',
        compute="_compute_offer_end_date",
        store=True,
        inverse="_inverse_offer_end_date",
    )
    url = odoo_fields.Char(
        string='Salary Configurator Link',
        compute="_compute_url",
    )
    is_simulation_offer = odoo_fields.Boolean(
        string='Simulation Offer',
        default=False,
    )
    has_sign_template = odoo_fields.Boolean(
        string='Sign Template Available',
        compute="_compute_has_sign_template",
        compute_sudo=True,
    )
    has_any_template = odoo_fields.Boolean(
        string='Any Sign Template Available',
        compute="_compute_has_any_template",
    )
    salary_amount = odoo_fields.Monetary(
        string='Salary',
    )
    structure_id = odoo_fields.Many2one(
        "hr.payroll.structure",
        string='Pay Structure',
    )
    structure_type_id = odoo_fields.Many2one(
        "hr.payroll.structure.type",
        string='Structure Type',
    )
    resource_calendar_id = odoo_fields.Many2one(
        "resource.calendar",
        string='Working Schedule',
    )
    gross_wage = odoo_fields.Monetary(
        string='Gross',
        compute="_compute_salary_metrics",
    )
    net_wage = odoo_fields.Monetary(
        string='Net',
        compute="_compute_salary_metrics",
    )
    monthly_benefits = odoo_fields.Monetary(
        string='Monthly Benefits',
        compute="_compute_salary_metrics",
    )
    yearly_benefits = odoo_fields.Monetary(
        string='Yearly Benefits',
        compute="_compute_salary_metrics",
    )
    yearly_employer_cost = odoo_fields.Monetary(
        string='Yearly Company Cost',
        compute="_compute_salary_metrics",
    )
    monthly_employer_cost = odoo_fields.Monetary(
        string='Monthly Company Cost',
        compute="_compute_salary_metrics",
    )
    work_time_rate = odoo_fields.Float(
        string='Working Time Rate',
        compute="_compute_salary_metrics",
    )
    is_contract_amendment = odoo_fields.Boolean(
        string='Contract Amendment',
        default=False,
    )
    future_version_date = odoo_fields.Date(
        string='Future Version Date',
    )

    @odoo_api.depends(
        "applicant_name",
        "employee_id",
        "job_title",
        "offer_create_date",
        "state",
    )
    def _compute_display_name(self):
        for offer in self:
            label = (
                offer.applicant_name
                or (
                    offer.employee_id.name
                    if offer.employee_id
                    else False
                )
                or offer.job_title
                or ""
            )
            offer.display_name = (
                f"Salary Offer - {label}"
                if label
                else f"Salary Offer #{offer.id}"
            )

    @odoo_api.depends("offer_create_date")
    def _compute_access_token(self):
        for offer in self:
            if offer.access_token:
                continue
            offer.access_token = uuid.uuid4().hex

    @odoo_api.model
    def _get_link_validity_days(self, parameter):
        raw = (
            self.env["ir.config_parameter"].sudo().get_str(parameter)
            or "30"
        )
        try:
            return max(1, int(raw))
        except (TypeError, ValueError):
            return 30

    @odoo_api.depends("offer_create_date")
    def _compute_validity_days_count(self):
        days = self._get_link_validity_days(
            "hr_contract_salary.access_token_validity"
        )
        for offer in self:
            offer.validity_days_count = days

    def _inverse_validity_days_count(self):
        for offer in self:
            if (
                offer.validity_days_count
                and offer.validity_days_count > 0
            ):
                self.env["ir.config_parameter"].sudo().set_str(
                    "hr_contract_salary.access_token_validity",
                    str(offer.validity_days_count),
                )

    @odoo_api.depends("offer_create_date", "validity_days_count")
    def _compute_offer_end_date(self):
        for offer in self:
            if offer.offer_create_date:
                offer.offer_end_date = (
                    offer.offer_create_date.date()
                    + timedelta(days=offer.validity_days_count or 0)
                )
            else:
                offer.offer_end_date = False

    def _inverse_offer_end_date(self):
        for offer in self:
            if offer.offer_end_date and offer.offer_create_date:
                offer.validity_days_count = max(
                    0,
                    (
                        offer.offer_end_date
                        - offer.offer_create_date.date()
                    ).days,
                )

    @odoo_api.depends("access_token")
    def _compute_url(self):
        base_url = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("web.base.url")
        )
        for offer in self:
            if offer.access_token:
                offer.url = (
                    f"{base_url}/salary_package/simulation/offer/{offer.id}"
                    f"?token={offer.access_token}"
                )
            else:
                offer.url = False

    @odoo_api.depends(
        "salary_amount",
        "contract_template_id",
        "structure_id",
        "is_simulation_offer",
    )
    def _compute_salary_metrics(self):
        for offer in self:
            template = offer.contract_template_id
            wage = (
                offer.salary_amount
                or getattr(template, "wage", 0.0)
                or 0.0
            )
            offer.gross_wage = wage
            offer.net_wage = wage
            offer.monthly_benefits = 0.0
            offer.yearly_benefits = 0.0
            offer.yearly_employer_cost = wage * 12
            offer.monthly_employer_cost = wage
            offer.work_time_rate = 1.0

    @odoo_api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            template = (
                self.env["hr.version"].browse(
                    vals["contract_template_id"]
                )
                if vals.get("contract_template_id")
                else self.env["hr.version"]
            )
            if template:
                defaults = {
                    "job_title": template.job_title
                    or template.job_id.name,
                    "employee_job_id": template.job_id.id,
                    "department_id": template.department_id.id,
                    "resource_calendar_id": template.resource_calendar_id.id,
                    "structure_type_id": template.structure_type_id.id,
                    "contract_start_date": template.contract_date_start,
                    "salary_amount": template.wage,
                }
                if template.sign_template_id and not vals.get(
                    "sign_template_id"
                ):
                    defaults["sign_template_id"] = (
                        template.sign_template_id.id
                    )
                structure = getattr(template, "structure_id", False)
                if structure and not vals.get("structure_id"):
                    defaults["structure_id"] = structure.id
                for field_name, value in defaults.items():
                    if field_name not in vals and value:
                        vals[field_name] = value
            if vals.get("applicant_id"):
                applicant = (
                    self.env["hr.applicant"]
                    .sudo()
                    .browse(vals["applicant_id"])
                )
                if (
                    not vals.get("employee_job_id")
                    and applicant.job_id
                ):
                    vals["employee_job_id"] = applicant.job_id.id
                if (
                    not vals.get("department_id")
                    and applicant.department_id
                ):
                    vals["department_id"] = applicant.department_id.id
                if not vals.get("job_title") and applicant.job_id:
                    vals["job_title"] = applicant.job_id.name
                if (
                    not vals.get("company_id")
                    and applicant.company_id
                ):
                    vals["company_id"] = applicant.company_id.id
            if not vals.get("contract_start_date"):
                vals["contract_start_date"] = odoo_fields.Date.today()
            if not vals.get("access_token"):
                vals["access_token"] = uuid.uuid4().hex
        offers = super().create(vals_list)
        for offer in offers:
            if (
                offer.contract_template_id
                and not offer.sign_template_signatories_ids
            ):
                commands = [
                    Command.create(
                        {
                            "sign_role_id": signatory.sign_role_id.id,
                            "signatory": signatory.signatory,
                            "partner_id": signatory.partner_id.id,
                            "order": signatory.order,
                        }
                    )
                    for signatory in offer.contract_template_id.sign_template_signatories_ids
                ]
                if commands:
                    offer.write(
                        {"sign_template_signatories_ids": commands}
                    )
        return offers

    @odoo_api.model
    def _get_default_struct_id(self):
        default_type = self.env["hr.payroll.structure.type"].search(
            [("default_struct_id", "!=", False)], limit=1
        )
        if default_type:
            return default_type.default_struct_id
        return self.env["hr.payroll.structure"].search(
            [("active", "=", True)], order="sequence, id", limit=1
        )

    @odoo_api.model
    def _get_default_resource_calendar_id(self):
        return self.env.company.resource_calendar_id

    @odoo_api.depends("sign_template_id")
    def _compute_has_sign_template(self):
        for offer in self:
            offer.has_sign_template = bool(
                offer.sudo().sign_template_id
            )

    @odoo_api.depends_context("uid")
    def _compute_has_any_template(self):
        SignTemplate = self.env["sign.template"]
        can_create = SignTemplate.has_access("create")
        for offer in self:
            if not can_create:
                offer.has_any_template = True
            else:
                offer.has_any_template = bool(
                    SignTemplate.search_count([])
                )

    def write(self, vals):
        if "employee_id" in vals and not vals.get("employee_id"):
            vals = dict(vals)
            vals.setdefault("employee_version_id", False)
            if not vals.get("contract_template_id"):
                vals.setdefault(
                    "structure_id", self._get_default_struct_id().id or False
                )
                company = (
                    self.env["res.company"].browse(vals["company_id"])
                    if vals.get("company_id")
                    else (self[:1].company_id or self.env.company)
                )
                vals.setdefault(
                    "resource_calendar_id",
                    company.resource_calendar_id.id or False,
                )
        elif "employee_id" in vals:
            employee = self.env["hr.employee"].browse(vals["employee_id"])
            vals = dict(vals)
            if (
                "resource_calendar_id" not in vals
                and employee.resource_calendar_id
            ):
                vals["resource_calendar_id"] = (
                    employee.resource_calendar_id.id
                )
            if "structure_id" not in vals and employee.structure_type_id:
                struct_id = (
                    employee.structure_type_id.default_struct_id.id
                )
                if struct_id:
                    vals["structure_id"] = struct_id
        return super().write(vals)

    def _get_offer_form_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": "hr.contract.salary.offer",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def _check_access_token(self, token):
        self.ensure_one()
        if not token or token != self.access_token:
            raise AccessError(
                self.env._(
                    'This salary configurator link is not valid.'
                )
            )
        if self.state in ("expired", "refused", "cancelled"):
            raise AccessError(
                self.env._(
                    'This salary offer is no longer available.'
                )
            )
        if (
            self.offer_end_date
            and self.offer_end_date
            < odoo_fields.Date.context_today(self)
        ):
            self.sudo().write({"state": "expired"})
            raise AccessError(
                self.env._('This salary offer has expired.')
            )
        return True

    def _get_benefits_domain(self):
        domain = [
            ("active", "=", True),
            ("is_configurable_benefit", "=", True),
        ]
        if self.structure_type_id:
            domain += [
                "|",
                ("structure_type_id", "=", self.structure_type_id.id),
                ("structure_type_id", "=", False),
            ]
        return domain

    def _serialize_benefit(self, benefit):
        return {
            "id": benefit.id,
            "name": benefit.name,
            "description": Markup(
                html_sanitize(benefit.description or "")
            ),
            "display_type": benefit.display_type,
            "slider_min": benefit.slider_min,
            "slider_max": benefit.slider_max,
            "slider_step": benefit.slider_step,
            "uom": benefit.uom,
            "icon": benefit.icon or "payments",
            "show_name": benefit.show_name,
            "folded": benefit.folded,
            "fold_label": benefit.fold_label or "",
            "checked": bool(
                self._get_benefit_server_state(benefit)
            ),
            "always_show_description": benefit.always_show_description,
            "value_type": benefit.value_type,
            "values": [
                {
                    "id": value.id,
                    "name": value.name,
                    "value": value.value or "",
                }
                for value in benefit.value_ids.filtered("active")
            ],
            "child_ids": benefit.benefit_ids.ids,
        }

    def _get_benefit_server_state(self, benefit):
        """Current checked state of a benefit on the offer's employee/version."""
        self.ensure_one()
        fold_field = benefit.fold_res_field_id
        if not fold_field or not fold_field.name:
            return False
        records = {
            "hr.version": self.employee_version_id
            or self.contract_template_id
            or self._get_simulation_version(),
            "hr.employee": self.employee_id,
        }
        record = records.get(fold_field.model)
        if record and fold_field.name in record._fields:
            return bool(record[fold_field.name])
        return False

    def _get_radio_choice_options(self, info):
        """Radio options from explicit values, else the linked model Selection field."""
        explicit_values = info.value_ids.filtered("active")
        if explicit_values:
            return [
                {"value": value.value, "name": value.name}
                for value in explicit_values
            ]
        field_ref = info.res_field_id
        model_name = field_ref.model if field_ref and field_ref.model in self.env else None
        field_name = field_ref.name if field_ref else None
        if not model_name and (info.name or "").strip().lower() in ("sex", "gender"):
            model_name = "hr.employee"
            field_name = "sex" if "sex" in self.env["hr.employee"]._fields else "gender"
        if not model_name or not field_name:
            return []
        field_def = self.env[model_name]._fields.get(field_name)
        selection = (
            getattr(field_def, "selection", None)
            if field_def
            else None
        )
        if callable(selection):
            try:
                selection = selection(self.env[model_name])
            except Exception:
                selection = None
        if not selection:
            return []
        return [
            {"value": str(choice_value), "name": str(choice_label)}
            for choice_value, choice_label in selection
        ]

    def _serialize_personal_info(self, info):
        options = []
        if info.display_type == "radio":
            options = self._get_radio_choice_options(info)
        elif info.dropdown_selection == "country":
            options = [
                {"value": str(country.id), "name": country.name}
                for country in self.env["res.country"].search(
                    [], order="name"
                )
            ]
        elif info.dropdown_selection == "state":
            options = [
                {"value": str(state.id), "name": state.name}
                for state in self.env["res.country.state"].search(
                    [], order="name"
                )
            ]
        elif info.dropdown_selection == "lang":
            options = [
                {"value": lang[0], "name": lang[1]}
                for lang in self.env["res.lang"].get_installed()
            ]
        else:
            options = [
                {"value": value.value, "name": value.name}
                for value in info.value_ids.filtered("active")
            ]
        return {
            "id": info.id,
            "name": info.name,
            "description": str(info.description or ""),
            "display_type": info.display_type,
            "is_required": info.is_required,
            "impacts_net_salary": info.impacts_net_salary,
            "applies_on": info.applies_on,
            "dropdown_selection": info.dropdown_selection,
            "parent_id": info.parent_id.id or False,
            "placeholder": info.placeholder or "",
            "default_value": info.default_value or "",
            "res_field": info.res_field_id.name or "",
            "type_id": info.type_id.id or False,
            "type_name": info.type_id.name or "",
            "options": options,
        }

    def _get_salary_package_payload(self):
        self.ensure_one()
        Benefit = self.env["hr.contract.salary.benefit"].sudo()
        benefits = Benefit.search(
            self._get_benefits_domain(), order="sequence, id"
        )
        PersonalInfo = self.env[
            "hr.contract.salary.personal.info"
        ].sudo()
        personal_infos = PersonalInfo.search(
            [("active", "=", True)], order="sequence, id"
        )
        Resume = self.env["hr.contract.salary.resume"].sudo()
        resume_rows = Resume.search(
            [("active", "=", True)], order="sequence, id"
        )
        categories = []
        for category in resume_rows.mapped("category_id").sorted(
            key=lambda c: (c.sequence, c.id)
        ):
            rows = [
                row
                for row in resume_rows.filtered(
                    lambda r, cat=category: r.category_id == cat
                )
                if (row.code or "") not in _METRIC_RESUME_CODES
            ]
            if not rows:
                continue
            categories.append(
                {
                    "id": category.id,
                    "name": category.name,
                    "rows": [
                        {
                            "id": row.id,
                            "name": row.name,
                            "value_type": row.value_type,
                            "code": row.code or "",
                            "fixed_value": row.fixed_value,
                            "uom": row.uom,
                            "impacts_monthly_total": row.impacts_monthly_total,
                        }
                        for row in rows
                    ],
                }
            )
        return {
            "offer_id": self.id,
            "currency_symbol": self.currency_id.symbol or "",
            "state": self.state,
            "applicant_name": self.applicant_name
            or (
                self.employee_id.name
                if self.employee_id
                else self.job_title or ""
            ),
            "job_title": self.job_title or "",
            "company_name": self.company_id.name,
            "benefits": [
                self._serialize_benefit(benefit)
                for benefit in benefits
            ],
            "personal_infos": [
                self._serialize_personal_info(info)
                for info in personal_infos
            ],
            "resume_categories": categories,
            "metrics": self._get_simulated_metrics({}),
        }

    def _get_selected_benefit_total(self, values):
        benefit_values = (values or {}).get("benefits") or {}
        total = 0.0
        Benefit = self.env["hr.contract.salary.benefit"]
        for benefit_id, raw_value in benefit_values.items():
            try:
                benefit = (
                    Benefit.browse(int(benefit_id)).sudo().exists()
                )
            except (TypeError, ValueError):
                continue
            if not benefit or benefit.uom != "currency":
                continue
            try:
                total += float(raw_value or 0.0)
            except (TypeError, ValueError):
                continue
        return total

    @odoo_api.model
    def _monthly_amount_from_budget(self, amount, budget_type):
        """Convert a budget input to a monthly gross amount for the calculator."""
        amount = float(amount or 0.0)
        if budget_type == "yearly_employer":
            return amount / 12.0
        return amount

    def _get_simulated_metrics(self, values):
        values = values or {}
        budget_type = values.get("budget_type") or "monthly_gross"
        base_salary = self.salary_amount or 0.0
        if not base_salary and self.contract_template_id:
            base_salary = self.contract_template_id.wage or 0.0
        benefits_total = self._get_selected_benefit_total(values)
        gross = base_salary + benefits_total
        net = gross
        employer_monthly = gross
        version = (
            self.employee_version_id or self._get_simulation_version()
        )
        if version:
            try:
                slip = version._generate_salary_simulation_payslip()
            except Exception:
                slip = self.env["hr.payslip"]
            if slip:
                gross = getattr(slip, "gross_wage", 0.0) or gross
                net = getattr(slip, "net_wage", 0.0) or gross
                employer_monthly = (
                    getattr(slip, "employer_cost", 0.0)
                    or employer_monthly
                )
        if values.get("salary"):
            try:
                gross = (
                    self._monthly_amount_from_budget(
                        values["salary"], budget_type
                    )
                    + benefits_total
                )
                base_salary = gross
                net = gross
                employer_monthly = gross
            except (TypeError, ValueError):
                pass
        return {
            "gross": gross,
            "net": net,
            "benefits": benefits_total,
            "employer_cost": employer_monthly,
            "yearly_benefits": benefits_total * 12.0,
            "yearly_employer_cost": employer_monthly * 12.0,
            "work_time_rate": self.work_time_rate or 1.0,
            "resume_values": self._get_resume_values(
                gross, net, benefits_total, employer_monthly
            ),
        }

    def _get_resume_values(self, gross, net, benefits, employer_cost):
        Resume = self.env["hr.contract.salary.resume"].sudo()
        rows = Resume.search([("active", "=", True)])
        result = {}
        mapping = {
            "basic": gross,
            "salary": gross,
            "gross": gross,
            "grossip": gross,
            "net": net,
            "benefits": benefits,
            "employer_cost": employer_cost,
            "monthly_total": gross + benefits,
            "taxable_salary_total": gross,
        }
        for row in rows:
            code = (row.code or "").strip().lower()
            if row.value_type == "fixed":
                value = row.fixed_value
            elif code in mapping:
                value = mapping[code]
            else:
                value = 0.0
            result[row.id] = value
        return result

    def _get_simulation_version(self):
        self.ensure_one()
        if self.employee_version_id:
            return self.employee_version_id
        if self.contract_template_id:
            return self.contract_template_id
        return self.env["hr.version"]

    def _onchange_benefit(self, payload):
        values = payload.get("values") or {}
        benefit_id = payload.get("benefit_id")
        result = self._get_simulated_metrics(values)
        benefit = self.env["hr.contract.salary.benefit"]
        try:
            benefit = benefit.browse(int(benefit_id)).sudo().exists()
        except (TypeError, ValueError):
            benefit = benefit
        return {
            "benefit": self._serialize_benefit(benefit)
            if benefit
            else False,
            "metrics": result,
        }

    def _onchange_personal_info(self, payload):
        values = payload.get("personal_infos") or {}
        PersonalInfo = self.env[
            "hr.contract.salary.personal.info"
        ].sudo()
        infos = PersonalInfo.search(
            [("active", "=", True)], order="sequence, id"
        )
        visibility = {}
        for info in infos:
            visible = True
            if info.parent_id:
                parent_value = values.get(str(info.parent_id.id))
                visible = bool(parent_value)
            visibility[str(info.id)] = visible
        known_fields = {
            info.res_field_id.name
            for info in infos
            if info.res_field_id
        }
        return {
            "visibility": visibility,
            "fields": sorted(name for name in known_fields if name),
            "metrics": self._get_simulated_metrics(
                {
                    "benefits": payload.get("benefits") or {},
                    "personal_infos": values,
                }
            ),
        }

    def _check_required_personal_info(self, payload):
        values = (payload or {}).get("personal_infos") or {}
        PersonalInfo = self.env[
            "hr.contract.salary.personal.info"
        ].sudo()
        infos = PersonalInfo.search(
            [("active", "=", True), ("is_required", "=", True)],
            order="sequence, id",
        )
        missing = []
        for info in infos:
            value = values.get(str(info.id))
            if value in (None, "", False, []):
                missing.append(info.name)
        if missing:
            raise ValidationError(
                self.env._(
                    'Please complete the required personal information: %s.',
                    ", ".join(missing),
                )
            )
        return True

    def _sync_state_from_sign_requests(self):
        for offer in self:
            requests = offer.sudo().sign_request_ids
            if not requests:
                continue
            if all(request.state == "signed" for request in requests):
                offer.sudo().write({"state": "full_signed"})
                version = offer.employee_version_id
                if version:
                    version.sudo().with_context(
                        skip_employee_tracking=True
                    ).write({"active": True})
                    employee = version.employee_id or offer.employee_id
                    if employee:
                        employee.sudo()._track_set_version_log_message(
                            version.sudo(), version.sudo()
                        )
            elif any(
                item.state == "completed"
                for request in requests
                for item in request.request_item_ids
            ):
                offer.sudo().write({"state": "half_signed"})
            elif any(
                request.state == "canceled" for request in requests
            ):
                offer.sudo().write({"state": "refused"})

    def _get_sign_request_partner(self, signatory, employee):
        if signatory.signatory == "partner":
            return signatory.partner_id
        if signatory.signatory == "hr":
            return self.env.user.partner_id
        return employee.work_contact_id or employee.user_id.partner_id

    def _get_mail_partner(self):
        """Partner used for the offer email, read with elevated access."""
        self.ensure_one()
        offer = self.sudo()
        if offer.applicant_id:
            return offer.applicant_id.partner_id
        if offer.employee_id:
            return (
                offer.employee_id.work_contact_id
                or offer.employee_id.user_id.partner_id
            )
        return self.env["res.partner"]

    def _get_offer_primary_email(self):
        """Primary e-mail address of the offer recipient (elevated lookup)."""
        self.ensure_one()
        offer = self.sudo()
        if offer.applicant_id:
            applicant = offer.applicant_id
            return (
                applicant.email_from
                or applicant.partner_id.email
                or ""
            )
        if offer.employee_id:
            employee = offer.employee_id
            return (
                employee.work_email
                or employee.private_email
                or ""
            )
        return ""

    def _create_sign_request(self, version):
        self.ensure_one()
        template = self.sign_template_id or version.sign_template_id
        if not template:
            return self.env["sign.request"]
        employee = version.employee_id or self.employee_id
        if not employee:
            return self.env["sign.request"]
        signatories = self.sign_template_signatories_ids
        if not signatories:
            signatories = version.sign_template_signatories_ids
        commands = []
        if signatories:
            for signatory in signatories.sorted(
                key=lambda s: (s.order, s.id)
            ):
                partner = self._get_sign_request_partner(
                    signatory, employee
                )
                commands.append(
                    Command.create(
                        {
                            "role_id": signatory.sign_role_id.id,
                            "partner_id": partner.id
                            if partner
                            else False,
                        }
                    )
                )
        else:
            for role in template.sign_item_role_ids.sorted(
                key=lambda r: (r.sequence, r.id)
            )[:1]:
                partner = (
                    employee.work_contact_id
                    or employee.user_id.partner_id
                )
                commands.append(
                    Command.create(
                        {
                            "role_id": role.id,
                            "partner_id": partner.id
                            if partner
                            else False,
                        }
                    )
                )
        request = (
            self.env["sign.request"]
            .sudo()
            .create(
                {
                    "template_id": template.id,
                    "reference": f"{template.name} - {employee.name}",
                    "subject": self.env._('Your salary package'),
                    "reference_doc": f"hr.version,{version.id}",
                    "validity": odoo_fields.Date.context_today(self)
                    + timedelta(days=30),
                    "salary_offer_id": self.id,
                    "request_item_ids": commands,
                }
            )
        )
        self.sudo().write(
            {"sign_request_ids": [Command.link(request.id)]}
        )
        if version._fields.get("sign_request_ids"):
            version.sudo().write(
                {"sign_request_ids": [Command.link(request.id)]}
            )
        offer_signatory_ids = self.sign_template_signatories_ids.ids
        if offer_signatory_ids:
            self.env["hr.contract.signatory"].sudo().browse(
                offer_signatory_ids
            ).write({"offer_id": self.id})
        return request

    def _submit_salary_package(self, payload):
        self.ensure_one()
        self._check_required_personal_info(payload)
        values = payload.get("personal_infos") or {}
        self._validate_bank_account_number(values)
        employee = self.employee_id or (
            self.applicant_id.employee_id
            if self.applicant_id
            else False
        )
        if not employee:
            name = (
                self.applicant_name
                or (
                    self.applicant_id.partner_name
                    if self.applicant_id
                    else False
                )
                or self.job_title
                or self.env._('New Employee')
            )
            employee = (
                self.env["hr.employee"]
                .sudo()
                .create(
                    {
                        "name": name,
                        "company_id": self.company_id.id,
                        "job_id": self.employee_job_id.id or False,
                        "department_id": self.department_id.id
                        or False,
                        "resource_calendar_id": (
                            self.resource_calendar_id.id or False
                        ),
                    }
                )
            )
            self.sudo().write({"employee_id": employee.id})
        if self.applicant_id and not self.applicant_id.employee_id:
            self.applicant_id.sudo().write(
                {"employee_id": employee.id}
            )
        effective_date = (
            self.future_version_date
            or self.contract_start_date
            or odoo_fields.Date.context_today(self)
        )
        version_values = {
            "employee_id": employee.id,
            "date_version": effective_date,
            "contract_date_start": self.contract_start_date,
            "contract_date_end": self.contract_end_date,
            "job_id": self.employee_job_id.id or False,
            "department_id": self.department_id.id or False,
            "resource_calendar_id": (
                self.resource_calendar_id.id
                or employee.resource_calendar_id.id
                or False
            ),
            "wage": self.salary_amount or 0.0,
            "structure_type_id": self.structure_type_id.id or False,
            "contract_template_id": self.contract_template_id.id
            or False,
            "applicant_id": self.applicant_id.id or False,
            "originated_offer_id": self.id,
            "sign_template_id": self.sign_template_id.id or False,
        }
        Version = self.env["hr.version"].sudo()
        existing_version = Version.search(
            [
                ("employee_id", "=", employee.id),
                ("date_version", "=", effective_date),
            ],
            limit=1,
        )
        if existing_version:
            version = existing_version
            update_values = {
                key: value
                for key, value in version_values.items()
                if key not in ("employee_id", "date_version")
            }
            version.with_context(skip_employee_tracking=True).write(
                update_values
            )
        else:
            version = Version.create(version_values)
        self._apply_personal_info_to_employee(
            employee, version, values
        )
        self.sudo().write({"employee_version_id": version.id})
        employee.sudo()._track_set_version_log_message(version.sudo())
        request = self._create_sign_request(version)
        if request:
            self.sudo().write({"state": "open"})
        redirect_url = self.url or ""
        if request and request.share_link:
            redirect_url = request.share_link
        return {
            "success": True,
            "offer_id": self.id,
            "version_id": version.id,
            "sign_request_id": request.id if request else False,
            "redirect_url": redirect_url,
        }

    def _apply_personal_info_to_employee(
        self, employee, version, values
    ):
        PersonalInfo = self.env[
            "hr.contract.salary.personal.info"
        ].sudo()
        infos = PersonalInfo.search([("active", "=", True)])
        for info in infos:
            raw_value = values.get(str(info.id))
            if raw_value in (None, "", False):
                continue
            if not info.res_field_id:
                continue
            field_name = info.res_field_id.name
            if (
                info.applies_on == "employee"
                and info.res_field_id.model == "hr.employee"
            ):
                target, value = employee, raw_value
            elif (
                info.applies_on == "version_personal"
                and info.res_field_id.model == "hr.version"
            ):
                target, value = version, raw_value
            elif (
                info.applies_on == "bank_account"
                and info.res_field_id.model == "res.partner.bank"
            ):
                self._write_bank_account_personal_info(
                    employee, field_name, raw_value
                )
                continue
            else:
                continue
            target.sudo().write({field_name: value})

    def _write_bank_account_personal_info(
        self, employee, field_name, raw_value
    ):
        partner = employee.work_contact_id
        if not partner:
            return
        Bank = self.env["res.partner.bank"].sudo()
        bank_account = employee.bank_account_ids[:1]
        if not bank_account:
            bank_account = Bank.search(
                [("partner_id", "=", partner.id)], limit=1
            )
        if not bank_account:
            bank_account = Bank.create(
                {
                    "partner_id": partner.id,
                    "account_number": raw_value,
                    "company_id": employee.company_id.id or False,
                }
            )
            if "bank_account_ids" in employee._fields:
                employee.sudo().write(
                    {"bank_account_ids": [Command.link(bank_account.id)]}
                )
        else:
            bank_account.write({field_name: raw_value})

    def _get_personal_info_bank_account_number(self, values):
        """Account number entered in the personal-info bank-account field."""
        PersonalInfo = self.env[
            "hr.contract.salary.personal.info"
        ].sudo()
        for info in PersonalInfo.search(
            [("active", "=", True), ("applies_on", "=", "bank_account")],
            order="sequence, id",
        ):
            field_ref = info.res_field_id
            if (
                field_ref.model != "res.partner.bank"
                or field_ref.name != "account_number"
            ):
                continue
            raw_value = (values or {}).get(str(info.id))
            if raw_value in (None, "", False):
                continue
            return str(raw_value)
        return False

    def _validate_bank_account_number(self, values):
        """Validate an IBAN-shaped personal-info bank account (R35)."""
        account_number = self._get_personal_info_bank_account_number(values)
        if not account_number:
            return True
        compact = re.sub(r"\W", "", account_number).upper()
        if len(compact) < 2 or not compact[:2].isalpha():
            return True
        Bank = self.env["res.partner.bank"]
        retrieve_account_type = getattr(Bank, "retrieve_account_type", None)
        if not callable(retrieve_account_type):
            return True
        account_type_field = Bank._fields.get("account_type")
        if account_type_field is None:
            return True
        selection = account_type_field.selection
        if callable(selection):
            selection = selection(Bank)
        if not any(key == "iban" for key, _label in selection or []):
            return True
        account_type = retrieve_account_type(compact)
        if account_type != "iban":
            raise ValidationError(
                self.env._(
                    "The bank account number %s is not a valid IBAN.",
                    account_number,
                )
            )
        return True

    def _post_feedback(self, payload):
        self.ensure_one()
        reason_id = payload.get("refusal_reason_id")
        reason = False
        if reason_id:
            try:
                reason = (
                    self.env[
                        "hr.contract.salary.offer.refusal.reason"
                    ]
                    .sudo()
                    .browse(int(reason_id))
                    .exists()
                )
            except (TypeError, ValueError):
                reason = False
        reason_name = payload.get("reason") or (
            reason.name
            if reason
            else self.env._('No reason provided')
        )
        self.sudo().write(
            {
                "state": "refused",
                "refusal_reason": reason.id if reason else False,
                "refusal_date": odoo_fields.Datetime.now(),
            }
        )
        self.message_post(
            body=self.env._('Offer declined: %s', reason_name)
        )
        return {
            "success": True,
            "offer_id": self.id,
            "state": self.state,
            "thank_you_url": (
                f"/salary_package/thank_you/{self.id}?token={self.access_token}"
            ),
        }

    def _get_calculator_data(self, employee_id=False, salary=False):
        self.ensure_one()
        return {
            "offer_id": self.id,
            "employee_id": employee_id
            or self.employee_id.id
            or False,
            "salary": salary
            if salary is not None
            else self.salary_amount,
            "metrics": self._get_simulated_metrics(
                {"salary": salary} if salary else {}
            ),
            "benefits": self._get_salary_package_payload()[
                "benefits"
            ],
        }

    @odoo_api.model
    def get_salary_calculator_data(
        self, employee_id=False, salary=False
    ):
        employees = (
            self.env["hr.employee"]
            .sudo()
            .search([], order="name", limit=200)
        )
        structures = (
            self.env["hr.payroll.structure"]
            .sudo()
            .search([], order="name")
        )
        structure_types = (
            self.env["hr.payroll.structure.type"]
            .sudo()
            .search([], order="name")
        )
        offer = (
            self.env["hr.contract.salary.offer"]
            .sudo()
            .new(
                {
                    "contract_start_date": odoo_fields.Date.context_today(
                        self
                    ),
                    "employee_id": employee_id or False,
                    "salary_amount": salary or 0.0,
                }
            )
        )
        return {
            "employees": [
                {
                    "id": employee.id,
                    "name": employee.name,
                    "wage": employee.wage or 0.0,
                    "job_title": employee.job_title or "",
                    "calendar_name": (
                        employee.resource_calendar_id.name
                        if employee.resource_calendar_id
                        else ""
                    ),
                    "hours_per_week": (
                        employee.resource_calendar_id.hours_per_week
                        if employee.resource_calendar_id
                        else 0.0
                    ),
                    "structure_id": (
                        getattr(employee, "structure_id", False)
                        and employee.structure_id.id
                        or False
                    ),
                }
                for employee in employees
            ],
            "structures": [
                {"id": s.id, "name": s.name} for s in structures
            ],
            "structure_types": [
                {"id": s.id, "name": s.name} for s in structure_types
            ],
            "budget_type": "yearly_employer",
            "benefits": [
                self._serialize_benefit(benefit)
                for benefit in self.env["hr.contract.salary.benefit"]
                .sudo()
                .search(
                    [
                        ("active", "=", True),
                        ("is_configurable_benefit", "=", True),
                    ],
                    order="sequence, id",
                )
            ],
            "metrics": offer._get_simulated_metrics(
                {"salary": salary} if salary else {}
            ),
            "currency_symbol": self.env.company.currency_id.symbol
            or "",
        }

    @odoo_api.model
    def simulate_salary_calculator(
        self,
        employee_id=False,
        salary=False,
        benefits=None,
        structure_id=False,
        budget_type=False,
    ):
        offer = (
            self.env["hr.contract.salary.offer"]
            .sudo()
            .new(
                {
                    "contract_start_date": odoo_fields.Date.context_today(
                        self
                    ),
                    "employee_id": employee_id or False,
                    "salary_amount": salary or 0.0,
                    "structure_id": structure_id or False,
                }
            )
        )
        return offer._get_simulated_metrics(
            {
                "salary": salary or 0.0,
                "benefits": benefits or {},
                "budget_type": budget_type or "monthly_gross",
            }
        )

    def action_send_by_email(self):
        for offer in self:
            template = self.env.ref(
                "hr_contract_salary.email_template_salary_offer",
                raise_if_not_found=False,
            )
            if template:
                template.sudo().send_mail(
                    offer.id,
                    force_send=False,
                    email_values={
                        "email_to": offer._get_offer_primary_email(),
                    },
                )
            else:
                offer.message_post(
                    body=self.env._(
                        'Salary offer sent to the recipient.'
                    )
                )
        return True

    def action_open_salary_configurator(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": self.url,
            "target": "new",
        }

    def action_refuse_offer(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Refuse Offer'),
            "res_model": "refuse.offer.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_offer_id": self.id},
        }

    def action_regenerate_token(self):
        for offer in self:
            offer.write({"access_token": uuid.uuid4().hex})
        return True

    def _cron_update_offer_state(self):
        today = odoo_fields.Date.context_today(self)
        expired_offers = self.sudo().search(
            [
                ("state", "in", ["open", "half_signed"]),
                ("offer_end_date", "!=", False),
                ("offer_end_date", "<", today),
            ]
        )
        expired_offers.write({"state": "expired"})
        return True

    def _cron_remove_simulation_offers(self):
        limit_date = odoo_fields.Datetime.now() - timedelta(days=1)
        simulation_offers = self.sudo().search(
            [
                ("is_simulation_offer", "=", True),
                ("create_date", "<", limit_date),
            ]
        )
        simulation_offers.unlink()
        return True
