# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar
import logging
from datetime import timedelta  #

from odoo import api, fields, models  #
from odoo.exceptions import UserError  #
from odoo.tools.safe_eval import safe_eval  #

_logger = logging.getLogger(__name__)  #

ALLOWED_WARNING_MODELS = (
    "hr.employee",
    "hr.version",
    "hr.leave",
    "hr.payslip",
    "hr.payslip.run",
    "res.partner.bank",
    "fleet.vehicle",
)


class HrPayrollWarning(models.Model):  #
    _name = "hr.payroll.warning"
    _description = "Payroll Warning"  #
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)  #
    description = fields.Text(translate=True)  #
    active = fields.Boolean(default=True)  #
    snooze_date = fields.Date(string="Snoozed Until")  #
    warning_type = fields.Selection(  #
        selection=[("domain", "Domain"), ("python", "Python")],  #
        required=True,
        default="domain",
        string="Evaluation Type",
    )
    is_in_contract = fields.Boolean(string="Checked In Contract", default=False)  #
    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        domain=[("model", "in", ALLOWED_WARNING_MODELS)],  #
    )
    model_name = fields.Char(related="model_id.model", store=True, string="Model Name")  #
    email_visibility_type_id = fields.Selection(  #
        selection=[
            ("assistant", "Payroll Assistant"),  #
            ("officer", "Payroll Officer"),  #
            ("admin", "Payroll Administrator"),  #
            ("employee", "Employee"),
        ],
        string="Email Visibility",
        default="admin",
    )
    visible_to = fields.Selection(  #
        selection=[
            ("assistant", "Payroll Assistant"),  #
            ("officer", "Payroll Officer"),  #
            ("admin", "Payroll Administrator"),  #
        ],
        required=True,
        default="assistant",
        string="Visible To",
    )
    warning_domain = fields.Char(string="Domain")  #
    block_payslips = fields.Boolean(string="Block Payslips", default=False)  #
    country_id = fields.Many2one("res.country", string="Country")  #
    warning_color_class = fields.Selection(  #
        selection=[
            ("warning", "Warning"),
            ("danger", "Danger"),
            ("primary", "Primary"),
            ("secondary", "Secondary"),
            ("info", "Info"),
            ("success", "Success"),
        ],
        default="warning",
        string="Color",
    )
    evaluation_code = fields.Text(string="Python Evaluation")  #
    sequence = fields.Integer(default=10)  #
    warning_offset_days = fields.Integer(default=0)  #
    closing_on = fields.Selection(  #
        selection=[
            ("today", "Today"),
            ("next_payslip", "Next Payslip"),  #
            ("contract_start", "Contract Start"),  #
            ("contract_end", "Contract End"),  #
        ],
        default="today",
        string="Closing On",
    )
    email_alert_days = fields.Integer(default=0)  #
    email_message = fields.Html(string="Email Message")  #
    button_name = fields.Char(string="Button Label")  #
    button_action = fields.Many2one(  #
        "ir.actions.actions", string="Button Action", ondelete="set null"  #
    )
    display_on_dashboard = fields.Boolean(default=True)  #
    display_on_model = fields.Boolean(default=True)  #

    @api.model
    def _get_visible_to_values(self):  #
        user = self.env.user
        if user.has_group("hr_payroll.group_hr_payroll_manager"):  #
            return ["assistant", "officer", "admin"]  #
        if user.has_group("hr_payroll.group_hr_payroll_officer"):  #
            return ["assistant", "officer"]  #
        return ["assistant"]

    @api.model
    def _get_allowed_company_ids(self):  #
        return self.env.context.get("allowed_company_ids") or self.env.companies.ids  #

    def _safe_eval_context(self, record=None):  #
        today = fields.Date.context_today(self)  #
        ctx = {
            "today": today,
            "date": fields.Date,
            "timedelta": timedelta,
            "env": self.env,
            "user": self.env.user,
        }
        if record is not None:
            ctx.update({
                "record": record,
                "object": record,
                "employee": getattr(record, "employee_id", False),  #
                "version": getattr(record, "version_id", False),  #
                "payslip": record if record._name == "hr.payslip" else False,  #
            })
        return ctx

    def _matches_record(self, record):  #
        """Return whether this warning applies to the given record."""  #
        self.ensure_one()
        model_name = self.model_id.model if self.model_id else record._name  #
        if model_name != record._name:  #
            return False
        if self.snooze_date and self.snooze_date > fields.Date.context_today(self):  #
            return False
        try:
            if self.warning_type == "domain":  #
                domain = safe_eval(
                    self.warning_domain or "[]", self._safe_eval_context(record)  #
                )
                if not isinstance(domain, list):  #
                    return False
                return bool(record.filtered_domain(domain))  #
            if self.warning_type == "python":  #
                code = self.evaluation_code or "False"  #
                return bool(safe_eval(code, self._safe_eval_context(record)))  #
        except (ValueError, SyntaxError, TypeError, ZeroDivisionError) as err:  #
            message = str(err)  #
            wrapped = message.split("(", 1)[0].strip() if "(" in message else ""  #
            if wrapped in ("NameError", "AttributeError", "KeyError", "IndexError"):  #
                raise  #
            raise UserError(
                self.env._(
                    "Payroll warning '%(name)s' could not be evaluated: %(error)s",
                    name=self.name,
                    error=err,
                )
            ) from err
        return False

    @api.model
    def _eval_untrusted_bank(self, record):  #
        """R9: untrusted bank account on a contract in effect today."""
        if not record:  #
            return False
        bank_accounts = getattr(record, "bank_account_ids", record.env["res.partner.bank"])  #
        untrusted = any(  #
            not getattr(account, "allow_out_payment", False) for account in bank_accounts  #
        )
        if not untrusted:  #
            return False
        domain = record.env["hr.version"]._get_contract_in_effect_today_domain()  #
        return bool(record.version_ids.filtered_domain(domain))  #

    def _get_current_attribute(self, record, name):  #
        """R11: read a dynamic value (attribute or JSON column) safely."""
        value = getattr(record, name, None)  #
        if value is None and name in record._fields:  #
            value = record[name]  #
        if isinstance(value, dict):  #
            return value  #
        return value  #

    def _get_candidate_records(self, warning):  #
        warning_sudo = warning.sudo()
        if not warning_sudo.model_id:
            return []
        model_name = warning_sudo.model_id.model  #
        try:
            model = self.env[model_name]
        except KeyError:
            return []
        model = model.sudo()
        domain = []
        if "company_id" in model._fields:  #
            domain.append(("company_id", "in", self._get_allowed_company_ids()))  #
        if warning.warning_type == "domain":  #
            try:
                parsed = safe_eval(
                    warning.warning_domain or "[]",  #
                    warning._safe_eval_context(None),  #
                )
            except (ValueError, SyntaxError) as err:  #
                raise UserError(
                    self.env._(
                        "Payroll warning '%(name)s' could not be evaluated: %(error)s",
                        name=warning.name,
                        error=err,
                    )
                ) from err
            if isinstance(parsed, list):
                domain += parsed
        return model.search(domain, limit=500)  #

    def _serialize_warning(self, warning, records, block_payslips=False):  #
        self.ensure_one()
        button_name = warning.button_name or ""  #
        button_action_id = warning.button_action.id or False  #
        if block_payslips:  #
            button_name = ""  #
            button_action_id = False  #
        return {
            "id": warning.id,
            "name": warning.name,
            "description": warning.description or "",  #
            "warning_color_class": warning.warning_color_class or "warning",  #
            "button_name": button_name,  #
            "button_action_id": button_action_id,  #
            "closing_on": warning.closing_on,  #
            "model": warning.model_name or "",  #
            "record_count": len(records),
            "records": [
                {
                    "id": record.id,
                    "display_name": record.display_name,  #
                    "model": record._name,
                }
                for record in records[:50]
            ],
            "snooze_date": fields.Date.to_string(warning.snooze_date)  #
            if warning.snooze_date
            else False,
        }

    @api.model
    def get_payroll_dashboard_warning_cards(  #
        self, warning_ids=None, block_payslips=False, include_model_warnings=False  #
    ):
        """Return the serialized warning cards visible to the current role."""  #
        today = fields.Date.context_today(self)  #
        domain = [
            ("active", "=", True),
            ("visible_to", "in", self._get_visible_to_values()),  #
            ("country_id", "in", [False] + self.env.companies.country_id.ids),  #
        ]
        if block_payslips:
            domain.append(("block_payslips", "=", True))  #
        if warning_ids:
            domain.append(("id", "in", warning_ids))  #
        if not include_model_warnings and not block_payslips:  #
            domain.append(("display_on_dashboard", "=", True))  #
        warnings = self.search(domain, order="sequence, id")  #
        warnings = warnings.filtered(
            lambda w: not w.snooze_date or w.snooze_date <= today  #
        )
        cards = []
        for warning in warnings:
            records = []
            if warning.model_id:
                candidates = warning._get_candidate_records(warning)  #
                matched = candidates.browse() if candidates else []  #
                for record in candidates:
                    if warning._matches_record(record):  #
                        if isinstance(matched, list):
                            matched.append(record)
                        else:
                            matched |= record
                records = matched
            if warning.model_id and not records:  #
                continue
            cards.append(  #
                warning._serialize_warning(warning, records, block_payslips=block_payslips)  #
            )  #
        return cards

    @api.model
    def get_record_issues(self, record):  #
        """Return the active warning issues matching a single record."""  #
        issues = []
        for warning in self.search([
            ("active", "=", True),
            ("display_on_model", "=", True),  #
            ("visible_to", "in", self._get_visible_to_values()),  #
        ]):
            if warning._matches_record(record):  #
                issues.append({
                    "id": warning.id,
                    "name": warning.name,
                    "description": warning.description or "",  #
                    "color": warning.warning_color_class or "warning",  #
                    "blocking": warning.block_payslips,  #
                })
        return issues

    @api.model
    def _get_month_season(self, month):  #
        if month in (12, 1, 2):
            return "winter"
        if month in (3, 4, 5):
            return "spring"
        if month in (6, 7, 8):
            return "summer"
        return "autumn"

    @api.model
    def _format_anchor_date(self, date_value):  #
        if not date_value:
            return ""
        return f"{calendar.month_abbr[date_value.month]} {date_value.day}"  #

    @api.model
    def get_payroll_dashboard_data(self):  #
        today = fields.Date.context_today(self)  #
        year, month = today.year, today.month  #
        previous_month, previous_year = month - 1, year  #
        if previous_month < 1:
            previous_month, previous_year = 12, year - 1  #
        months = []
        for y_val, m_val in ((previous_year, previous_month), (year, month)):  #
            months.append({
                "year": y_val,
                "month": m_val,
                "label": f"{calendar.month_name[m_val]} {y_val}",  #
                "short": calendar.month_abbr[m_val],  #
                "season": self._get_month_season(m_val),  #
            })
        runs = self.env["hr.payslip.run"].search(  #
            [("state", "not in", ("03_paid", "04_cancel"))],  #
            order="date_start asc",
            limit=5,
        )
        state_labels = dict(
            self.env["hr.payslip.run"]._fields["state"].selection  #
        )
        end_day = calendar.monthrange(year, month)[1]  #
        end_anchor = f"{calendar.month_abbr[month]} {end_day}"  #
        if runs and runs[0].date_end:
            end_anchor = self._format_anchor_date(runs[0].date_end)  #
        return {
            "today": fields.Date.to_string(today),  #
            "anchor_start": f"{calendar.month_abbr[previous_month]} 1",  #
            "anchor_today": self.env._("Today"),  #
            "anchor_end": end_anchor,
            "warning_cards": self.get_payroll_dashboard_warning_cards(),  #
            "payruns": [
                {
                    "id": run.id,
                    "name": run.name,
                    "date_start": fields.Date.to_string(run.date_start)  #
                    if run.date_start
                    else False,
                    "date_end": fields.Date.to_string(run.date_end) if run.date_end else False,  #
                    "employee_count": run.employee_count,  #
                    "total_employer_cost": run.total_employer_cost,  #
                    "net_sum": run.net_sum,
                    "state": run.state,
                    "state_label": state_labels.get(run.state, run.state),  #
                    "currency_id": run.currency_id.id or False,  #
                }
                for run in runs
            ],
            "months": months,
        }

    def action_adjust_payslip(self):  #
        """Open the correction wizard without the paid-payslip option."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Adjust Payslips"),  #
            "res_model": "hr.payslip.correction.wizard",  #
            "view_mode": "form",
            "target": "new",  #
            "context": {"default_correct_paid_payslips": False},  #
        }

    def action_open_duplicate_payslips(self):  #
        """Open the duplicated payslips matched by this warning."""
        self.ensure_one()
        records = self._get_matched_records()  #
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Duplicate Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",  #
            "domain": [("id", "in", records.ids)],  #
        }

    def _get_matched_records(self):  #
        self.ensure_one()
        candidates = self._get_candidate_records(self)  #
        if not candidates:  #
            return self.env[self.model_id.model] if self.model_id else self.env["hr.payslip"]  #
        return candidates.filtered(lambda record: self._matches_record(record))  #

    def action_snooze(self, snooze_date=None):  #
        """Hide the warning from the dashboard until the given date."""  #
        if isinstance(snooze_date, str):  #
            snooze_date = fields.Date.to_date(snooze_date)  #
        if not snooze_date:
            snooze_date = fields.Date.context_today(self) + timedelta(days=7)  #
        self.write({"snooze_date": snooze_date})  #
        return True

    @api.model
    def _cron_payroll_warning_email_alert(self):  #
        """Send alert emails for active warnings matching records."""  #
        template = self.env.ref(
            "hr_payroll.mail_template_payroll_warning_alert", raise_if_not_found=False  #
        )
        warnings = self.search([
            ("active", "=", True),
            ("email_alert_days", ">", 0),
            ("display_on_dashboard", "=", True),  #
        ])
        for warning in warnings:
            if warning.snooze_date and warning.snooze_date > fields.Date.context_today(self):  #
                continue
            records = warning._get_candidate_records(warning)  #
            matched = (records.filtered(
                lambda record, w=warning: w._matches_record(record)  #
            ) if records else [])
            if not matched:
                continue
            if template:
                template.send_mail(warning.id, force_send=False)  #
            else:
                _logger.info(
                    "Payroll warning %s matched %s records.", warning.id, len(matched)  #
                )
        return True