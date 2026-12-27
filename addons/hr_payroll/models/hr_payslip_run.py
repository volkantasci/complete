# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging
from datetime import timedelta  #

from dateutil.relativedelta import relativedelta  #
from odoo import Command, api, fields, models  #
from odoo.exceptions import UserError  #

_logger = logging.getLogger(__name__)  #


class HrPayslipRun(models.Model):  #
    _name = "hr.payslip.run"
    _description = "Pay Run"
    _inherit = ["mail.thread", "mail.activity.mixin"]  #
    _order = "date_start desc, id desc"  #

    active = fields.Boolean(default=True)  #
    name = fields.Char(
        compute="_compute_name", inverse="_inverse_name", store=True, string="Reference"  #
    )
    slip_ids = fields.One2many("hr.payslip", "payslip_run_id", string="Payslips")  #
    state = fields.Selection(
        selection=[
            ("00_draft", "Draft"),
            ("01_ready", "Ready"),
            ("02_close", "Done"),
            ("03_paid", "Paid"),
            ("04_cancel", "Cancelled"),
        ],
        compute="_compute_state",
        store=True,
        index=True,
    )
    color = fields.Integer(compute="_compute_color", string="Color Index")  #
    date_start = fields.Date(
        required=True, compute="_compute_dates", inverse="_inverse_dates",  #
        store=True, string="Start Date",  #
    )
    date_end = fields.Date(
        required=True, compute="_compute_dates", inverse="_inverse_dates",  #
        store=True, string="End Date",  #
    )
    structure_id = fields.Many2one(  #
        "hr.payroll.structure", required=True, ondelete="restrict", index=True,  #
        string="Pay Structure",
    )
    use_worked_day_lines = fields.Boolean(related="structure_id.use_worked_day_lines")  #
    payslip_count = fields.Integer(compute="_compute_counts", store=True)  #
    payslips_with_warnings = fields.Integer(compute="_compute_counts", store=True)  #
    payslips_with_errors = fields.Integer(compute="_compute_counts", store=True)  #
    empty_payslips = fields.Integer(compute="_compute_counts", store=True)  #
    company_id = fields.Many2one(
        "res.company", required=True, index=True,  #
        default=lambda self: self.env.company,  #
    )
    country_id = fields.Many2one(related="company_id.country_id", store=True)  #
    country_code = fields.Char(related="country_id.code")  #
    currency_id = fields.Many2one(  #
        related="company_id.currency_id", string="Currency"  #
    )
    payment_report = fields.Binary(string="Payment Report", attachment=True, copy=False)  #
    payment_report_filename = fields.Char(copy=False)  #
    payment_report_format = fields.Char(copy=False)  #
    payment_report_date = fields.Datetime(copy=False)  #
    total_employer_cost = fields.Monetary(  #
        compute="_compute_sums", store=True, string="Total Cost"  #
    )
    gross_sum = fields.Monetary(compute="_compute_sums", store=True, string="Gross")  #
    net_sum = fields.Monetary(compute="_compute_sums", store=True, string="Net")  #
    version_ids = fields.Many2many(  #
        "hr.version",
        "hr_payroll_payslip_run_version_rel",  #
        "payslip_run_id",
        "version_id",
        compute="_compute_version_ids",  #
        store=True,
        string="Employee Versions",
    )
    employee_count = fields.Integer(compute="_compute_counts", store=True)  #
    employee_type_ids = fields.Many2many(  #
        "hr.employee.type", string="Employee Types"  #
    )
    structure_domain = fields.Char(  #
        compute="_compute_structure_domain", string="Structure Domain"  #
    )
    payslip_generate_and_send_trigger = fields.Selection(  #
        related="company_id.payslip_generate_and_send_trigger",  #
        string="Generate And Send Trigger",  #
    )

    _dates_check = models.Constraint(  #
        "CHECK (date_start IS NULL OR date_end IS NULL OR date_start <= date_end)",  #
        "The pay run start date must be earlier than or equal to its end date.",  #
    )

    @api.depends("date_start", "date_end", "company_id")  #
    def _compute_name(self):
        for run in self:
            if run.date_start and run.date_end:  #
                run.name = (
                    f"{fields.Date.to_string(run.date_start)} - "  #
                    f"{fields.Date.to_string(run.date_end)}"  #
                )
            else:
                run.name = self.env._("New Pay Run")  #

    def _inverse_name(self):
        pass

    @api.depends("slip_ids.state")  #
    def _compute_state(self):
        for run in self:
            states = run.slip_ids.mapped("state")  #
            if not states:
                run.state = "00_draft"
            elif all(s == "cancel" for s in states):  #
                run.state = "04_cancel"
            elif any(s == "paid" for s in states):  #
                run.state = "03_paid"
            elif any(s == "validated" for s in states):  #
                run.state = "02_close"
            else:
                run.state = "01_ready"

    @api.depends("state")
    def _compute_color(self):
        colors = {
            "00_draft": 0,
            "01_ready": 1,
            "02_close": 10,
            "03_paid": 7,
            "04_cancel": 8,
        }
        for run in self:
            run.color = colors.get(run.state, 0)  #

    @api.depends("date_start", "date_end")  #
    def _compute_dates(self):
        for run in self:
            if run.date_start and run.date_end:  #
                continue
            today = fields.Date.context_today(run)  #
            first_day = today.replace(day=1)  #
            last_day = first_day + relativedelta(months=1) - timedelta(days=1)  #
            run.date_start = run.date_start or first_day  #
            run.date_end = run.date_end or last_day  #

    def _inverse_dates(self):
        pass

    @api.depends("slip_ids", "slip_ids.state", "slip_ids.line_ids")  #
    def _compute_counts(self):
        for run in self:
            slips = run.slip_ids
            run.payslip_count = len(slips)  #
            run.payslips_with_warnings = len(slips.filtered(lambda s: s.warning_count))  #
            run.payslips_with_errors = len(slips.filtered(lambda s: s.error_count))  #
            run.empty_payslips = len(slips.filtered(lambda s: not s.line_ids))  #
            run.employee_count = len(slips.mapped("employee_id"))  #

    @api.depends("slip_ids", "slip_ids.line_ids", "slip_ids.line_ids.total")  #
    def _compute_sums(self):
        for run in self:
            lines = run.slip_ids.line_ids
            employer = gross = net = 0.0
            for line in lines:
                employer += line.employer_cost  #
                codes = {cat.code for cat in line.salary_rule_id.category_ids}  #
                if "GROSS" in codes:
                    gross += line.total
                if "NET" in codes:
                    net += line.total
            run.total_employer_cost = employer  #
            run.gross_sum = gross
            run.net_sum = net

    @api.depends("slip_ids", "slip_ids.version_id")  #
    def _compute_version_ids(self):  #
        for run in self:
            run.version_ids = run.slip_ids.mapped("version_id")  #

    def _compute_structure_domain(self):  #
        for run in self:
            run.structure_domain = "[('type_id', '!=', False)]"  #

    # ------------------------------------------------------------------  #
    # Lifecycle
    # ------------------------------------------------------------------  #

    def action_draft(self):
        """Reset pay runs to draft with officer guard and cancel-then-draft route."""
        for run in self:
            if run.slip_ids.filtered(
                lambda s: s.state in ("validated", "paid")
            ) and not self.env.user.has_group("hr_payroll.group_hr_payroll_officer"):
                raise UserError(
                    self.env._(
                        "Only users with Payroll Officer rights can reset validated "
                        "or paid pay runs to draft."
                    )
                )
        for run in self:
            paid_slips = run.slip_ids.filtered(lambda s: s.state == "paid")
            if paid_slips:
                run.slip_ids._raise_paid_slips_error(paid_slips)
            run.slip_ids.action_payslip_draft()
            run.write(
                {
                    "payment_report": False,
                    "payment_report_filename": False,
                    "payment_report_format": False,
                    "payment_report_date": False,
                }
            )
        return True

    def _recompute_version_from_employee(self, employees):
        """Recompute this run's version list from the given employees' payslips."""
        runs = self
        if not runs:
            runs = self.search([])
        employee_ids = employees.ids if employees else []
        for run in runs:
            slips = run.slip_ids
            if employee_ids and slips:
                slips = slips.filtered(lambda s: s.employee_id.id in employee_ids)
            versions = slips.mapped("version_id")
            run.write({"version_ids": [Command.set(versions.ids)]})
        return True

    def action_confirm(self):
        """Compute every member payslip in chronological layers."""  #
        for run in self:
            slips = run.slip_ids.sorted(key=lambda s: (s.employee_id.id, s.date_from))  #
            slips.compute_sheet()
            run._sync_version_ids()
        return True

    def _sync_version_ids(self):
        for run in self:
            versions = run.slip_ids.mapped("version_id")  #
            run.version_ids = [Command.set(versions.ids)]  #
        return True

    def action_validate(self):
        """Validate all draft member payslips (Officer rights required)."""  #
        self.ensure_one()
        if not self.env.user.has_group("hr_payroll.group_hr_payroll_officer"):  #
            raise UserError(
                self.env._(
                    "Only users with Payroll Officer rights can validate pay runs."  #
                )
            )
        clean_ctx = {
            key: value
            for key, value in self.env.context.items()
            if key not in ("default_state", "default_slip_ids", "default_payslip_run_id")
        }
        self.with_context(clean_ctx).slip_ids.action_payslip_done()  #
        return True

    def action_paid(self):
        self.slip_ids.action_payslip_paid()  #
        return True

    def action_unpaid(self):
        self.slip_ids.action_payslip_unpaid()  #
        return True

    def action_correct(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Correct Payslips"),  #
            "res_model": "hr.payslip.correction.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_ids": [(6, 0, self.slip_ids.ids)]},  #
        }

    def action_payment_report(self, export_format="csv"):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payment Report"),  #
            "res_model": "hr.payroll.payment.report.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payslip_run_id": self.id,  #
                "default_payslip_ids": [
                    (6, 0, self.slip_ids.filtered(lambda s: s.state == "validated").ids)
                ],  #
                "default_export_format": export_format,  #
                "default_effective_date": fields.Date.context_today(self),  #
            },
        }

    def action_add_employees(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Add Employees"),  #
            "res_model": "hr.employee",
            "view_mode": "kanban,list,form",  #
            "context": {
                "default_company_id": self.company_id.id,  #
                "active_test": False,
            },
        }

    def _get_start_payrun_warnings(self):  #
        """Warnings raised before starting the pay run for its versions and leaves."""  #
        self.ensure_one()
        Warning = self.env["hr.payroll.warning"]  #
        versions = self.version_ids
        if not versions and self.employee_type_ids:  #
            versions = self.env["hr.version"].search([  #
                ("company_id", "=", self.company_id.id),  #
                ("employee_type_id", "in", self.employee_type_ids.ids),  #
            ])
        employees = versions.mapped("employee_id")  #
        leaves = self.env["hr.leave"].search([  #
            ("employee_id", "in", employees.ids),  #
            ("state", "=", "validate"),
            ("date_from", "<=", self.date_end),  #
            ("date_to", ">=", self.date_start),  #
        ]) if employees else self.env["hr.leave"]  #
        warnings = []
        candidates = Warning.search([
            ("active", "=", True),
            ("display_on_model", "=", True),  #
        ])
        for warning in candidates:
            model_name = warning.model_id.model if warning.model_id else ""  #
            if model_name == "hr.version":  #
                records = versions.filtered(lambda v, w=warning: w._matches_record(v))  #
            elif model_name == "hr.employee":  #
                records = employees.filtered(lambda e, w=warning: w._matches_record(e))  #
            elif model_name == "hr.leave":  #
                records = leaves.filtered(
                    lambda leave, w=warning: w._matches_record(leave)  #
                )
            else:
                records = False
            if records:
                warnings.append({
                    "id": warning.id,
                    "name": warning.name,
                    "description": warning.description or "",  #
                    "color": warning.warning_color_class or "warning",  #
                    "records": [record.display_name for record in records[:50]],  #
                })
        return warnings

    def action_start_payrun_with_warnings(self):  #
        self.ensure_one()
        warnings = self._get_start_payrun_warnings()  #
        if warnings:
            return {
                "type": "ir.actions.client",
                "tag": "hr_payroll.payrun_start_warning",  #
                "params": {"payrun_id": self.id, "warnings": warnings},  #
            }
        return self.action_confirm()

    @api.model
    def _cron_auto_post_payruns(self):  #
        """Create monthly pay runs for auto-post employee types, per company.

        R44/A58: iterate the allowed companies; resolve the default structure
        through the structure type (``default_struct_id``); skip companies or
        employee types without a default structure without raising, while the
        other companies still get their runs.
        """
        today = fields.Date.context_today(self)  #
        period_start = today.replace(day=1)  #
        period_end = period_start + relativedelta(months=1) - timedelta(days=1)  #
        types = self.env["hr.employee.type"].search([("payroll_auto_post", "=", True)])  #
        if not types:  #
            return True  #
        companies = self.env.companies or self.env.company  #
        for employee_type in types:  #
            for company in companies:  #
                run_vals = self._prepare_auto_post_payrun_vals(  #
                    employee_type, company, period_start, period_end  #
                )  #
                if not run_vals:  #
                    continue  #
                existing = self.search_count([  #
                    ("company_id", "=", company.id),  #
                    ("employee_type_ids", "in", [employee_type.id]),  #
                    ("date_start", "=", period_start),  #
                    ("date_end", "=", period_end),  #
                ])  #
                if existing:  #
                    continue  #
                structure = run_vals["structure_id"]  #
                versions = run_vals.pop("_versions")  #
                run = self.create(run_vals)  #
                slips = self.env["hr.payslip"]  #
                for version in versions:  #
                    slips |= slips.create({  #
                        "employee_id": version.employee_id.id,  #
                        "version_id": version.id,  #
                        "struct_id": (version.structure_id or structure).id,  #
                        "date_from": period_start,  #
                        "date_to": period_end,  #
                        "company_id": company.id,  #
                        "payslip_run_id": run.id,  #
                    })  #
                if slips:  #
                    slips.compute_sheet()  #
        return True  #

    @api.model
    def _prepare_auto_post_payrun_vals(  #
        self, employee_type, company, period_start, period_end  #
    ):  #
        """Return run values for a type/company, or False when it is skipped."""
        versions = self.env["hr.version"].search([  #
            ("company_id", "=", company.id),  #
            ("employee_type_id", "=", employee_type.id),  #
            ("active", "=", True),  #
        ])  #
        structure_types = versions.mapped("structure_type_id")  #
        default_structure = structure_types.mapped("default_struct_id")[:1]  #
        if not versions or not default_structure:  #
            # Never fall back to an arbitrary structure: a company without a  #
            # default structure for the employee type is skipped cleanly.  #
            _logger.info(  #
                "Skipping auto-post pay run for %s / %s: no default structure.",  #
                employee_type.display_name, company.display_name,  #
            )  #
            return False  #
        return {  #
            "company_id": company.id,  #
            "structure_id": default_structure.id,  #
            "date_start": period_start,  #
            "date_end": period_end,  #
            "employee_type_ids": [(6, 0, [employee_type.id])],  #
            "_versions": versions,  #
        }  #

    def action_open_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("payslip_run_id", "=", self.id)],  #
            "context": {"default_payslip_run_id": self.id},  #
        }

    def action_open_payrun_workspace(self):  #
        """Open the full-width workspace listing the member payslips."""  #
        self.ensure_one()
        view = self.env.ref("hr_payroll.hr_payslip_run_workspace_form")  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.display_name,
            "res_model": "hr.payslip.run",  #
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

    def action_open_payrun_details(self):  #
        """Open the detailed pay run form kept for configuration fields."""  #
        self.ensure_one()
        view = self.env.ref("hr_payroll.hr_payslip_run_form")  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Pay Run Details"),  #
            "res_model": "hr.payslip.run",  #
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

    def action_open_add_payslip(self):  #
        self.ensure_one()
        context = {
            "default_payslip_run_id": self.id,  #
            "default_struct_id": self.structure_id.id,  #
            "default_company_id": self.company_id.id,  #
            "default_date_from": fields.Date.to_string(self.date_start),  #
            "default_date_to": fields.Date.to_string(self.date_end),  #
        }
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("New Payslip"),  #
            "res_model": "hr.payslip",
            "view_mode": "form",
            "context": context,
            "target": "current",
        }

    def action_preview_account_move(self):  #
        """Placeholder overridden when payroll accounting is installed."""  #
        return False

    def action_generate_payslips_pdf(self):  #
        for run in self:
            for slip in run.slip_ids:
                slip._generate_pdf()
        return True

    def action_generate_payslips_pdf_send_by_email(self):  #
        self.action_generate_payslips_pdf()  #
        return self.slip_ids.action_send_by_email()  #
