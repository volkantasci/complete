# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar
from datetime import timedelta  #

from odoo import Command, api, fields, models  #
from odoo.tools import date_utils  #


class HrPayslipCompute(models.Model):  #
    _inherit = "hr.payslip"

    @api.depends("employee_id", "date_from")  #
    def _compute_name(self):
        for slip in self:
            if slip.employee_id and slip.date_from:  #
                slip.name = f"{slip.employee_id.name} {slip.date_from.strftime('%m/%Y')}"  #
            else:
                slip.name = self.env._("Draft Payslip")  #

    @api.depends("date_from", "date_to")  #
    def _compute_period_label(self):  #
        for slip in self:
            if slip.date_from and slip.date_to:  #
                start = slip.date_from.strftime("%b %-d")  #
                stop = slip.date_to.strftime("%b %-d")  #
                slip.period_label = f"{start} \u2192 {stop}"  #
            else:
                slip.period_label = ""

    def _compute_pdf_preview(self):  #
        can_view = self.env.user.has_group("hr_payroll.group_payslip_display")  #
        for slip in self:
            available = bool(
                can_view
                and slip.id
                and (
                    slip.state in ("validated", "paid")  #
                    or self.env["ir.attachment"].sudo().search_count([  #
                        ("res_model", "=", "hr.payslip"),  #
                        ("res_id", "=", slip.id),
                        ("mimetype", "=", "application/pdf"),  #
                    ])
                )
            )
            slip.pdf_preview = available

    @api.depends("employee_id", "date_from", "version_id")  #
    def _compute_version_id(self):  #
        for slip in self:
            current = slip.version_id
            if current and current.employee_id == slip.employee_id:  #
                outdated = bool(
                    not slip.date_from
                    or not current.date_version
                    or current.date_version <= slip.date_from  #
                )
                if outdated:  #
                    continue
            versions = slip.employee_id.version_ids.filtered(  #
                lambda v, slip=slip: not v.date_version  #
                or v.date_version <= (slip.date_from or v.date_version)  #
            )
            if not versions:
                versions = slip.employee_id.version_ids  #
            ordered = versions.sorted("date_version", reverse=True)  #
            slip.version_id = ordered[:1] if ordered else slip.env["hr.version"]  #

    @api.depends("employee_id", "employee_id.version_ids")  #
    def _compute_allowed_version_ids(self):  #
        for slip in self:
            slip.allowed_version_ids = slip.employee_id.version_ids  #

    @api.depends("version_id", "version_id.structure_id", "struct_id")  #
    def _compute_struct_id(self):
        for slip in self:
            if slip.struct_id:
                continue
            structure = (
                slip.version_id.structure_id
                if slip.version_id
                else slip.env["hr.payroll.structure"]  #
            )  #
            slip.struct_id = structure

    @api.depends("employee_id", "employee_id.department_id", "employee_id.job_id")  #
    def _compute_org_dimensions(self):  #
        for slip in self:
            version = slip.version_id if slip.version_id.exists() else False  #
            department = getattr(version, "department_id", False) if version else False  #
            job = getattr(version, "job_id", False) if version else False  #
            slip.department_id = department or slip.employee_id.department_id  #
            slip.job_id = job or slip.employee_id.job_id  #
            employee_type = getattr(version, "employee_type_id", False) if version else False  #
            slip.employee_type_id = employee_type  #

    @api.depends("employee_id", "employee_id.company_id", "version_id")  #
    def _compute_company_id(self):  #
        for slip in self:
            version = slip.version_id
            company = (
                (version.company_id if version else False)  #
                or slip.employee_id.company_id  #
            )
            if not company:
                company = self.env.company
            slip.company_id = company
            slip.currency_id = company.currency_id  #

    @api.depends("company_id", "date_from", "company_id.payroll_config_ids")  #
    def _compute_payroll_config_id(self):  #
        for slip in self:
            if not slip.company_id:
                slip.payroll_config_id = False  #
                continue
            candidates = slip.company_id.payroll_config_ids.filtered(  #
                lambda c, slip=slip: not c.date_version  #
                or c.date_version <= (slip.date_from or c.date_version)  #
            ).sorted("date_version", reverse=True)  #
            slip.payroll_config_id = candidates[:1]  #

    @api.depends("date_from", "schedule_pay")  #
    def _compute_date_to(self):
        for slip in self:
            if not slip.date_from:
                slip.date_to = False
                continue
            slip.date_to = slip._get_period_end(slip.date_from, slip.schedule_pay)  #

    @api.model
    def _get_period_end_for(self, date_from, schedule_pay):  #
        """Return the period end for a start date and schedule."""  #
        date_from = fields.Date.to_date(date_from)  #
        if schedule_pay == "weekly":
            return date_from + timedelta(days=6)  #
        if schedule_pay == "bi-weekly":  #
            return date_from + timedelta(days=13)  #
        if schedule_pay == "semi-monthly":  #
            if date_from.day <= 15:
                return date_from.replace(day=15)  #
            last_day = calendar.monthrange(date_from.year, date_from.month)[1]  #
            return date_from.replace(day=last_day)  #
        if schedule_pay == "quarterly":  #
            return date_utils.end_of(date_from, "quarter")  #
        if schedule_pay in ("annually", "semi-annually"):  #
            return date_utils.end_of(date_from, "year" if schedule_pay == "annually" else "half")  #
        # monthly and other schedules default to the calendar month  #
        last_day = calendar.monthrange(date_from.year, date_from.month)[1]  #
        return date_from.replace(day=last_day)  #

    def _get_period_end(self, date_from, schedule_pay):  #
        self.ensure_one()
        return self._get_period_end_for(date_from, schedule_pay)  #

    @api.depends("state", "error_count", "warning_count", "credit_note")  #
    def _compute_state_display(self):  #
        for slip in self:
            if slip.state == "cancel":
                slip.state_display = "06_cancel"  #
            elif slip.state == "paid":
                slip.state_display = "05_paid"  #
            elif slip.state == "validated":  #
                slip.state_display = "04_validated"  #
            elif slip.error_count:
                slip.state_display = "01_error"  #
            elif slip.warning_count:
                slip.state_display = "02_warning"  #
            else:
                slip.state_display = "03_draft"  #

    @api.depends("state")
    def _compute_paid(self):
        for slip in self:
            slip.paid = slip.state == "paid"  #

    @api.depends("salary_attachment_ids")  #
    def _compute_salary_attachment_count(self):  #
        for slip in self:
            slip.salary_attachment_count = len(slip.salary_attachment_ids)  #

    @api.depends("worked_days_line_ids", "worked_days_line_ids.number_of_days",  #
                 "worked_days_line_ids.number_of_hours", "worked_days_line_ids.is_paid")  #
    def _compute_worked_totals(self):  #
        for slip in self:
            lines = slip.worked_days_line_ids  #
            slip.sum_worked_days = sum(lines.mapped("number_of_days"))  #
            slip.sum_worked_hours = sum(lines.mapped("number_of_hours"))  #
            paid = lines.filtered("is_paid")  #
            slip.sum_worked_paid_days = sum(paid.mapped("number_of_days"))  #
            slip.sum_worked_paid_hours = sum(paid.mapped("number_of_hours"))  #

    @api.depends("line_ids", "line_ids.amount", "line_ids.salary_rule_id",  #
                 "line_ids.salary_rule_id.category_ids", "struct_id")  #
    def _compute_totals(self):
        for slip in self:
            basic = gross = net = employer = 0.0  #
            for line in slip.line_ids:
                codes = {cat.code for cat in line.salary_rule_id.category_ids}  #
                amount = line.total
                if "BASIC" in codes:
                    basic += amount
                if "GROSS" in codes:
                    gross += amount
                if "NET" in codes:
                    net += amount
                if line.salary_rule_id.appears_on_employee_cost_dashboard:  #
                    employer += amount
            slip.basic_wage = basic
            slip.gross_wage = gross
            slip.net_wage = net
            slip.employer_cost = employer

    @api.depends("net_wage", "struct_id")  #
    def _compute_negative_net(self):  #
        for slip in self:
            slip.has_negative_net_to_report = slip.net_wage < 0  #
            slip.negative_net_to_report = slip.net_wage < 0  #

    @api.depends("issues", "error_count")  #
    def _compute_issue_counts(self):  #
        for slip in self:
            issues = slip.issues or []
            slip.error_count = sum(1 for issue in issues if issue.get("severity") == "error")  #
            slip.warning_count = sum(1 for issue in issues if issue.get("severity") != "error")  #

    @api.depends("version_id", "date_from", "date_to", "done_date", "worked_days_line_ids",  #
                 "version_id.contract_date_start", "version_id.contract_date_end",  #
                 "version_id.date_version", "version_id.active",  #
                 "employee_id.version_ids.date_version",  #
                 "employee_id.version_ids.contract_date_start",  #
                 "employee_id.version_ids.contract_date_end")  #
    def _compute_is_wrong_version(self):  #
        for slip in self:
            slip.is_wrong_version = slip._get_is_wrong_version()  #

    def _get_expected_version(self):  #
        """Version in effect at the payslip start date."""
        self.ensure_one()
        if not self.employee_id or not self.date_from:  #
            return self.env["hr.version"]  #
        versions = self.employee_id.version_ids.filtered(  #
            lambda v: not v.date_version or v.date_version <= self.date_from  #
        )
        if not versions:  #
            versions = self.employee_id.version_ids  #
        return versions.sorted("date_version", reverse=True)[:1]  #

    def _get_is_wrong_version(self):  #
        self.ensure_one()
        version = self.version_id  #
        if not version:  #
            return False
        expected = self._get_expected_version()  #
        if expected and expected != version:  #
            return True
        if version.active is False:  #
            return True
        if self.state == "draft" and self.edited:  #
            return False
        worked = self.worked_days_line_ids  #
        built_on = min(worked.mapped("create_date")) if worked else self.done_date  #
        if not built_on:  #
            built_on = self.create_date  #
        for candidate in self.employee_id.version_ids:  #
            if candidate == version:  #
                continue
            date_version = candidate.date_version  #
            if not date_version or not (self.date_from < date_version <= self.date_to):  #
                continue
            created = candidate.create_date  #
            if not created or created <= built_on:  #
                continue
            same_contract = bool(  #
                candidate.contract_date_start  #
                and candidate.contract_date_start == version.contract_date_start  #
            )
            if same_contract:  #
                return True
            next_contract = bool(  #
                version.contract_date_end  #
                and candidate.contract_date_start  #
                and candidate.contract_date_start  #
                == version.contract_date_end + timedelta(days=1)  #
            )
            if not next_contract:  #
                continue
            has_out_of_contract = any(  #
                line.code == "000.00" for line in worked  #
            )
            departure_written = bool(  #
                getattr(candidate, "departure_id", False)  #
                and candidate.write_date  #
                and candidate.write_date > built_on  #
            )
            if (  #
                not has_out_of_contract  #
                and departure_written  #
                and (worked or getattr(candidate, "departure_id", False))  #
            ):  #
                return True
        return False

    @api.depends("version_id", "employee_id", "date_from", "date_to", "payslip_run_id",  #
                 "is_wrong_version")  #
    def _compute_wrong_data_flags(self):  #
        for slip in self:
            version = slip.version_id
            slip.is_wrong_company_version = bool(  #
                version and slip.company_id and version.company_id  #
                and version.company_id != slip.company_id  #
            )
            slip.has_wrong_leaves = False
            slip.has_wrong_data = bool(
                slip.error_count or slip.is_wrong_version or slip.is_wrong_company_version  #
            )

    @api.depends("is_correction_payslip", "origin_payslip_id", "line_ids", "line_ids.total")  #
    def _compute_correction_net_delta(self):  #
        for slip in self:
            if not slip.is_correction_payslip or not slip.origin_payslip_id:  #
                slip.correction_net_delta = 0.0  #
                continue
            slip.correction_net_delta = slip.net_wage - slip.origin_payslip_id.net_wage  #

    @api.depends("related_payslip_ids")  #
    def _compute_related_payslip_count(self):  #
        for slip in self:
            slip.related_payslip_count = len(slip.related_payslip_ids)  #

    # ------------------------------------------------------------------  #
    # Computation engine (multi-round evaluation, localdict, YTD)  #
    # ------------------------------------------------------------------  #

    def compute_sheet(self):
        """Compute salary rules for the given payslips in chronological order."""  #
        for slip in self.sorted(key=lambda s: (s.employee_id.id, s.date_from)):  #
            slip._compute_sheet_single()
        if self:  #
            self.write({"compute_date": fields.Date.context_today(self)})  #
            # R20/W2: a recompute discards hand edits; clear the flag.  #
            edited = self.filtered(lambda slip: slip.state == "draft" and slip.edited)  #
            if edited:  #
                edited.with_context(payslip_skip_auto_compute=True).write(  #
                    {"edited": False}  #
                )  #
        return True

    def _compute_sheet_single(self):  #
        self.ensure_one()
        if self.struct_id:
            if self.id:
                # R20/W2: a directly edited worked-days write computes with the  #
                # edited rows; every other recompute refreshes worked days from  #
                # work entries/schedule (baseline behaviour).  #
                if not self.env.context.get("payslip_skip_worked_days_sync"):  #
                    self._sync_worked_days()
                self._sync_salary_attachments()  #
        if self.id:
            self.line_ids.unlink()
        else:
            self.line_ids = [Command.clear()]  #
        if not self.struct_id:
            return
        localdict = self._get_localdict()  #
        rules = self.struct_id.rule_ids.filtered("active").sorted(  #
            key=lambda r: (r.round_of_computation, r.sequence)  #
        )
        for rule in rules:
            # reset per-rule evaluation values  #
            localdict["result_rules"].pop(rule.code, None)  #
            if not rule._satisfy_condition(localdict):  #
                continue
            amount = rule._compute_rule(localdict)  #
            inputs_by_code = localdict.get("input_records") or {}  #
            input_lines = inputs_by_code.get(rule.code)  #
            if rule.amount_select == "property_input" and input_lines and len(input_lines) > 1:  #
                # one payslip line per input line sharing the same code  #
                for input_line in input_lines:  #
                    self._create_payslip_line(
                        rule, input_line.amount, localdict,  #
                        explanation=self._get_rule_explanation(rule, input_line.amount),  #
                    )
            else:
                self._create_payslip_line(
                    rule, amount, localdict,
                    explanation=self._get_rule_explanation(rule, amount),  #
                )

    def _get_localdict(self, work_entries=None):  #
        """Evaluation context shared by every rule of the payslip."""  #
        self.ensure_one()
        worked_days = {}
        for line in self.worked_days_line_ids.sorted("sequence"):  #
            worked_days[line.code] = line
        worked_days["number_of_days"] = self.sum_worked_days  #
        worked_days["number_of_hours"] = self.sum_worked_hours  #
        inputs = {}
        input_records = {}
        for input_line in self.input_line_ids.sorted("sequence"):  #
            inputs[input_line.code] = inputs.get(input_line.code, 0.0) + input_line.amount  #
            input_records.setdefault(input_line.code, self.env["hr.payslip.input"])  #
            input_records[input_line.code] |= input_line  #
        worked_lines = self.worked_days_line_ids  #
        paid_days = sum(
            line.number_of_days for line in worked_lines if line.is_paid  #
        )
        worked_days["paid_days"] = paid_days  #
        worked_days["scheduled_days"] = self.sum_worked_days  #
        worked_days["scheduled_hours"] = self.sum_worked_hours  #
        localdict = {
            "employee": self.employee_id,
            "version": self.version_id,
            "payslip": self,
            "company": self.company_id,
            "payroll_config": self.payroll_config_id,  #
            "worked_days": worked_days,
            "inputs": inputs,
            "input_records": input_records,  #
            "categories": {},
            "result_rules": {},
        }
        if work_entries is not None:
            localdict["work_entries"] = work_entries  #
        return localdict

    def _get_percentage_base(self, rule, amount, localdict):  #
        """Resolve the base of a percentage rule and the rate applied to it."""  #
        self.ensure_one()
        rate = rule.amount_percentage or 0.0  #
        base = 0.0
        if rule.amount_percentage_base:  #
            expr = rule.amount_percentage_base  #
            try:
                from odoo.tools.safe_eval import safe_eval  #

                base = float(safe_eval(expr, dict(localdict)) or 0.0)  #
            except Exception:
                base = 0.0
        if not base and rate:
            base = (amount or 0.0) * 100.0 / rate  #
        return base, rate

    def _create_payslip_line(self, rule, amount, localdict, explanation=""):  #
        self.ensure_one()
        ytd_amount = amount
        rate = 100.0
        line_amount = amount
        if rule.amount_select == "percentage":  #
            line_amount, rate = self._get_percentage_base(rule, amount, localdict)  #
            ytd_amount = line_amount * rate / 100.0  #
        ytd = 0.0
        if self.ytd_computation:
            ytd = self._get_ytd_amount(rule.code, ytd_amount)  #
        values = {
            "slip_id": self.id if isinstance(self.id, int) else False,  #
            "salary_rule_id": rule.id,
            "version_id": self.version_id.id if self.version_id else False,  #
            "employee_id": self.employee_id.id,  #
            "sequence": rule.sequence,
            "rate": rate,
            "quantity": 1.0,
            "amount": line_amount,
            "ytd": ytd,
            "explanation": explanation,
        }
        if not isinstance(self.id, int):  #
            values.pop("slip_id", None)
            line = self.env["hr.payslip.line"].new(values)  #
            self.line_ids |= line
            return line
        return self.env["hr.payslip.line"].with_context(  #
            payslip_line_from_compute=True  #
        ).create(values)  #

    def _get_rule_explanation(self, rule, amount):  #
        self.ensure_one()
        template = rule.explanation_template  #
        if not template:
            return ""
        from odoo.tools.safe_eval import safe_eval  #

        localdict = self._get_localdict()  #
        localdict["result"] = amount
        try:
            return str(safe_eval(template, localdict))  #
        except Exception:
            return template

    def _get_ytd_amount(self, code, current_amount=0.0):  #
        self.ensure_one()
        if not self.ytd_computation or not self.version_id:  #
            return 0.0
        year_start = self._get_ytd_year_start()  #
        prior = self.env["hr.payslip.line"].search([  #
            ("employee_id", "=", self.employee_id.id),  #
            ("code", "=", code),
            ("slip_id.state", "in", ("validated", "paid")),  #
            ("slip_id.id", "!=", self.id),  #
            ("slip_id.date_from", ">=", year_start),  #
            ("slip_id.date_from", "<", self.date_from),  #
        ])
        return sum(prior.mapped("total")) + (current_amount or 0.0)  #

    def _get_ytd_year_start(self):  #
        self.ensure_one()
        company = self.company_id
        day = getattr(company, "ytd_reset_day", 1) or 1  #
        month = getattr(company, "ytd_reset_month", 1) or 1  #
        year = self.date_from.year
        if (self.date_from.month, self.date_from.day) < (month, day):  #
            year -= 1
        try:
            return self.date_from.replace(year=year, month=month, day=day)  #
        except ValueError:
            return self.date_from.replace(year=year, month=12, day=31)  #

    def _get_payslip_lines(self, forced_category_map=None):  #
        """Return the computed lines grouped for reports and dashboards."""  #
        self.ensure_one()
        lines = self.line_ids.sorted(key=lambda line: (line.sequence, line.id))  #
        if forced_category_map:
            return lines, forced_category_map  #
        return lines, {}

    def action_refresh_from_work_entries(self):  #
        """Regenerate worked day lines from the employee's work entries."""  #
        for slip in self:
            slip._sync_worked_days()
        return True

    def _get_worked_day_lines(self, versions=None, work_entries=None, out_of_contract=False):  #
        """Build worked day line values for the given versions/intervals."""  #
        self.ensure_one()
        if work_entries is None:
            work_entries = self._get_period_work_entries()  #
        grouped = {}
        for entry in work_entries:
            work_entry_type = getattr(entry, "work_entry_type_id", False)  #
            if not work_entry_type:
                continue
            if (  #
                self.is_company_executive  #
                and getattr(work_entry_type, "count_as", False) == "absence"  #
            ):  #
                work_entry_type = self._get_regular_work_entry_type()  #
            hours = getattr(entry, "duration", 0.0) or 0.0  #
            if not hours:
                date_start = getattr(entry, "date_start", False)  #
                date_stop = getattr(entry, "date_stop", False)  #
                if date_start and date_stop:
                    hours = (date_stop - date_start).total_seconds() / 3600.0  #
            grouped[work_entry_type] = grouped.get(work_entry_type, 0.0) + hours  #
        lines = []
        for work_entry_type, hours in grouped.items():  #
            lines.append({
                "work_entry_type_id": work_entry_type.id,  #
                "number_of_days": hours / 8.0 if hours else 0.0,  #
                "number_of_hours": hours,
                "period_start_date": self.date_from,  #
                "period_end_date": self.date_to,  #
                "category_options_ids": [
                    (6, 0, work_entry_type.optional_category_ids.ids)  #
                ],
            })
        return lines

    def _get_period_work_entries(self):  #
        self.ensure_one()
        try:
            work_entry_model = self.env["hr.work.entry"]  #
        except KeyError:
            return []
        entries = work_entry_model.sudo().search([  #
            ("employee_id", "=", self.employee_id.id),  #
            ("date_start", "<=", self.date_to),  #
            ("date_stop", ">=", self.date_from),  #
        ])
        return entries.filtered(
            lambda entry: getattr(entry, "state", "valid")  #
            not in ("cancel", "cancelled", "draft")  #
        )

    def _get_leave_worked_day_values(self):  #
        """Aggregate approved time off in the payslip period by work entry type."""  #
        self.ensure_one()
        leaves = self.env["hr.leave"].search([  #
            ("employee_id", "=", self.employee_id.id),  #
            ("state", "=", "validate"),
            ("date_from", "<=", self.date_to),  #
            ("date_to", ">=", self.date_from),  #
        ])
        grouped = {}
        for leave in leaves:
            work_entry_type = getattr(leave, "work_entry_type_id", False)  #
            if not work_entry_type:
                continue
            if self.is_company_executive:  #
                work_entry_type = self._get_regular_work_entry_type()  #
            entry = grouped.setdefault(work_entry_type.id, {  #
                "work_entry_type_id": work_entry_type.id,  #
                "number_of_days": 0.0,
                "number_of_hours": 0.0,
                "category_ids": set(),
            })
            days = leave.number_of_days or 0.0  #
            hours = getattr(leave, "number_of_hours", 0.0) or 0.0  #
            if not hours and days:
                hours = days * 8.0
            entry["number_of_days"] += days  #
            entry["number_of_hours"] += hours  #
            options = getattr(leave, "category_options_ids", False)  #
            if options:
                entry["category_ids"].update(options.ids)  #
        values = []
        for entry in grouped.values():  #
            values.append({
                "work_entry_type_id": entry["work_entry_type_id"],  #
                "number_of_days": entry["number_of_days"],  #
                "number_of_hours": entry["number_of_hours"],  #
                "period_start_date": self.date_from,  #
                "period_end_date": self.date_to,  #
                "category_options_ids": [(6, 0, sorted(entry["category_ids"]))],  #
            })
        return values

    def _get_scheduled_period_totals(self):  #
        """Scheduled working days and hours of the period for this version."""  #
        self.ensure_one()
        calendar = getattr(self.version_id, "resource_calendar_id", False)  #
        hours = 0.0
        if calendar:
            try:
                hours = calendar.get_work_hours_count(  #
                    self.date_from, self.date_to, compute_leaves=False  #
                ) or 0.0
            except (AttributeError, TypeError):  #
                hours = 0.0
        if not hours:
            day = self.date_from
            weekdays = 0
            while day <= self.date_to:
                if day.weekday() < 5:
                    weekdays += 1
                day += timedelta(days=1)
            hours = weekdays * 8.0
        hours_per_day = 0.0
        if calendar:
            hours_per_day = getattr(calendar, "hours_per_day", 0.0) or 0.0  #
            if not hours_per_day:
                hours_per_week = getattr(calendar, "hours_per_week", 0.0) or 0.0  #
                days_per_week = getattr(calendar, "days_per_week", 5) or 5  #
                if hours_per_week:
                    hours_per_day = hours_per_week / days_per_week  #
        if not hours_per_day:
            hours_per_day = 8.0
        return hours / hours_per_day, hours  #

    def _get_regular_work_entry_type(self):  #
        self.ensure_one()
        work_type = False
        if self.struct_id and self.struct_id.type_id:  #
            work_type = self.struct_id.type_id.default_work_entry_type_id  #
        if not work_type:
            work_type = self.env.ref(
                "hr_work_entry.generic_work_entry_type_attendance",  #
                raise_if_not_found=False,
            )
        if not work_type:
            work_type = self.env["hr.work.entry.type"].search([], limit=1)  #
        return work_type

    def _sync_worked_days(self):
        """Regenerate worked days from the schedule and approved time off."""  #
        self.ensure_one()
        if self.ignore_worked_day_lines or not self.struct_id.use_worked_day_lines:  #
            self.worked_days_line_ids.unlink()  #
            return
        self.worked_days_line_ids.unlink()  #
        if not self.version_id:
            return True
        leave_values = self._get_leave_worked_day_values()  #
        if self.is_company_executive:  #
            leave_values = []  #
        leave_days = sum(values["number_of_days"] for values in leave_values)  #
        leave_hours = sum(values["number_of_hours"] for values in leave_values)  #
        scheduled_days, scheduled_hours = self._get_scheduled_period_totals()  #
        regular_days = max(scheduled_days - leave_days, 0.0)  #
        regular_hours = max(scheduled_hours - leave_hours, 0.0)  #
        lines_values = []
        work_type = self._get_regular_work_entry_type()  #
        if work_type and (regular_days > 0 or regular_hours > 0):  #
            options = getattr(work_type, "optional_category_ids", False)  #
            lines_values.append({
                "work_entry_type_id": work_type.id,  #
                "number_of_days": regular_days,  #
                "number_of_hours": regular_hours,  #
                "period_start_date": self.date_from,  #
                "period_end_date": self.date_to,  #
                "category_options_ids": [(6, 0, options.ids if options else [])],  #
            })
        lines_values.extend(leave_values)  #
        sequence = 10
        for values in lines_values:
            values.update({
                "payslip_id": self.id,
                "version_id": self.version_id.id,  #
                "sequence": sequence,
            })
            self.env["hr.payslip.worked_days"].create(values)  #
            sequence += 1
        return True

    def _sync_salary_attachments(self):  #
        """Attach active payslip adjustments and refresh their input lines."""  #
        self.ensure_one()
        if not self.id or self.state != "draft" or not self.employee_id:  #
            return self.env["hr.salary.attachment"]  #
        domain = [
            ("state", "=", "1_open"),
            ("employee_id", "=", self.employee_id.id),  #
            ("date_start", "<=", self.date_to),  #
            "|",
            ("date_end", "=", False),
            ("date_end", ">=", self.date_from),  #
        ]
        if self.company_id:
            domain.append(("company_id", "=", self.company_id.id))  #
        attachments = self.env["hr.salary.attachment"].search(domain)  #
        stale = self.input_line_ids.filtered(  #
            lambda line: line.salary_attachment_id  #
            and line.salary_attachment_id not in attachments  #
        )  #
        if stale:  #
            stale.unlink()  #
        if not attachments:
            return attachments
        self.salary_attachment_ids = [Command.link(a.id) for a in attachments]  #
        existing = {
            line.salary_attachment_id.id: line  #
            for line in self.input_line_ids  #
            if line.salary_attachment_id
        }
        for attachment in attachments:  #
            amount = attachment._get_payment_amount(attachment.amount)  #
            if amount <= 0:
                continue
            values = {
                "salary_rule_id": attachment.salary_rule_id.id,  #
                "custom_name": attachment.description or False,  #
                "amount": amount,
            }
            line = existing.get(attachment.id)  #
            if line:
                line.write(values)
            else:
                values.update({
                    "payslip_id": self.id,
                    "salary_attachment_id": attachment.id,  #
                    "sequence": 10,
                })
                self.env["hr.payslip.input"].create(values)  #
        return attachments
