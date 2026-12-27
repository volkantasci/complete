# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import logging

from odoo import api, fields, models  #
from odoo.exceptions import ValidationError  #

_logger = logging.getLogger(__name__)  #

_PARAMETER_CACHE: dict = {}


class HrRuleParameter(models.Model):  #
    _name = "hr.rule.parameter"
    _description = "Rule Parameter"  #
    _inherit = ["mail.thread", "mail.activity.mixin"]  #
    _order = "name, id"

    name = fields.Char(required=True, translate=True, tracking=True)  #
    code = fields.Char(required=True, tracking=True)  #
    active = fields.Boolean(default=True)  #
    description = fields.Html()
    country_id = fields.Many2one("res.country", string="Country")  #
    parameter_version_ids = fields.One2many(  #
        "hr.rule.parameter.value", "rule_parameter_id", string="Versions"  #
    )
    current_value_one_line = fields.Text(  #
        compute="_compute_current_value_one_line", string="Current Value"  #
    )
    valid_since = fields.Date(
        compute="_compute_valid_since", string="Valid Since"  #
    )
    salary_rule_ids = fields.Many2many(  #
        "hr.salary.rule",
        compute="_compute_salary_rule_ids",  #
        string="Used By Salary Rules",  #
    )
    salary_rule_count = fields.Integer(  #
        compute="_compute_salary_rule_ids", string="Rule Count"  #
    )
    modified_by_user = fields.Boolean(default=False, readonly=True)  #
    created_by_user = fields.Boolean(default=False, readonly=True)  #

    _code_active_uniq = models.UniqueIndex(  #
        "(code) WHERE (active IS TRUE)",  #
        "Active rule parameters must have unique codes.",  #
    )

    @api.depends("parameter_version_ids", "parameter_version_ids.date_from")  #
    def _compute_current_value_one_line(self):  #
        for parameter in self:
            value = parameter._get_current_version_value()  #
            parameter.current_value_one_line = (  #
                str(value) if value is not None else ""  #
            )

    @api.depends("parameter_version_ids", "parameter_version_ids.date_from")  #
    def _compute_valid_since(self):  #
        for parameter in self:
            versions = parameter.parameter_version_ids.sorted("date_from")  #
            parameter.valid_since = versions[0].date_from if versions else False  #

    def _compute_salary_rule_ids(self):  #
        rules = self.env["hr.salary.rule"].with_context(active_test=False)  #
        for parameter in self:
            rules_in = rules.search([("amount_python_compute", "ilike", parameter.code)])  #
            parameter.salary_rule_ids = rules_in  #
            parameter.salary_rule_count = len(rules_in)  #

    def _get_current_version_value(self, date_value=None):  #
        """Latest effective version value for an optional target date."""  #
        self.ensure_one()
        date_value = date_value or fields.Date.context_today(self)  #
        versions = self.parameter_version_ids.filtered(  #
            lambda v: v.date_from and v.date_from <= date_value  #
        ).sorted("date_from", reverse=True)  #
        if not versions:
            return None
        return versions[0].parameter_value  #

    def _get_parameter_cache_key(self, code, date=None):  #
        """R17: cache key by code, date, allowed companies and superuser flag."""
        user = self.env.user
        companies = tuple(sorted(self.env.companies.ids))  #
        is_superuser = bool(self.env.su or user._is_superuser())  #
        return (code, date or False, companies, is_superuser)  #

    def _get_country_filter_domain(self):  #
        """Country filter for parameter values: user company countries or global."""
        if self.env.su or self.env.user._is_superuser():  #
            return []
        countries = self.env.companies.mapped("country_id").ids  #
        return ["|", ("country_id", "=", False), ("country_id", "in", countries)]  #

    def _find_parameter_value(self, code, date=None):  #
        """Read the effective parameter value with elevated access and country filter."""
        Value = self.env["hr.rule.parameter.value"].sudo()  #
        target_date = date or fields.Date.context_today(self)  #
        domain = [("code", "=", code), ("date_from", "<=", target_date)]  #
        domain += self._get_country_filter_domain()  #
        return Value.search(domain, order="date_from desc, id desc", limit=1)  #

    def _get_parameter_from_code(self, code, date=None, raise_if_missing=True):  #
        """Resolve a parameter code to its effective-dated Python literal value."""
        cache_key = self._get_parameter_cache_key(code, date)  #
        if cache_key in _PARAMETER_CACHE:  #
            return _PARAMETER_CACHE[cache_key]  #
        parameter = self.with_context(active_test=False).search([("code", "=", code)], limit=1)  #
        if not parameter:  #
            if raise_if_missing:  #
                raise ValidationError(
                    self.env._("Unknown rule parameter code '%(code)s'.", code=code)  #
                )
            return None
        value_record = self._find_parameter_value(code, date)  #
        raw = value_record.parameter_value if value_record else None  #
        if raw is None:  #
            if raise_if_missing:  #
                raise ValidationError(
                    self.env._(
                        "Rule parameter '%(code)s' has no value effective on %(date)s.",  #
                        code=code,
                        date=date or fields.Date.context_today(self),  #
                    )
                )
            return None
        try:  #
            value = ast.literal_eval(raw)  #
        except (ValueError, SyntaxError) as err:  #
            _logger.warning("Rule parameter %s holds an invalid Python literal.", code)  #
            if raise_if_missing:  #
                raise ValidationError(
                    self.env._(
                        "Rule parameter '%(code)s' does not hold a valid Python literal value.",  #
                        code=code,
                    )
                ) from err
            return None
        _PARAMETER_CACHE[cache_key] = value  #
        return value
    def action_reset_rule_parameter(self):  #
        """Payroll Manager only: force the country payroll data reload."""
        if not self.env.user.has_group("hr_payroll.group_hr_payroll_manager"):  #
            self.env["hr.salary.rule"]._check_payroll_manager_only()  #
        self.env["hr.payslip"].with_context(  #
            hr_payroll_force_data_reload=True  #
        )._run_payroll_data_update(force=True)  #
        return True

    def action_open_salary_rules(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Salary Rules"),  #
            "res_model": "hr.salary.rule",  #
            "view_mode": "list,form",
            "domain": [("code", "ilike", self.code)],  #
        }

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            item.setdefault("created_by_user", True)  #
            prepared.append(item)
        return super().create(prepared)  #

    def write(self, vals):
        new_vals = dict(vals)
        if "modified_by_user" not in new_vals:  #
            new_vals["modified_by_user"] = True  #
        res = super().write(new_vals)
        self._invalidate_parameter_cache()  #
        return res

    def _invalidate_parameter_cache(self):  #
        _PARAMETER_CACHE.clear()
        return True


class HrRuleParameterValue(models.Model):  #
    _name = "hr.rule.parameter.value"  #
    _description = "Rule Parameter Value"  #
    _inherit = ["mail.track.mixin"]  #
    _order = "date_from desc, id desc"  #

    rule_parameter_id = fields.Many2one(  #
        "hr.rule.parameter",
        required=True,
        ondelete="cascade",
        index=True,
    )
    code = fields.Char(related="rule_parameter_id.code", store=True)  #
    date_from = fields.Date(required=True, index=True)  #
    parameter_value = fields.Text(  #
        required=True,
        help="Python literal value, for example 0.14 or {'rate': 0.2}.",  #
    )
    country_id = fields.Many2one(
        related="rule_parameter_id.country_id", store=True, string="Country"  #
    )
    modified_by_user = fields.Boolean(default=False, readonly=True)  #

    _param_date_uniq = models.UniqueIndex(  #
        "(rule_parameter_id, date_from) WHERE (rule_parameter_id IS NOT NULL)",  #
        "A parameter cannot have two versions effective on the same date.",  #
    )

    @api.constrains("parameter_value")  #
    def _check_parameter_value(self):  #
        for value in self:
            try:
                ast.literal_eval(value.parameter_value)  #
            except (ValueError, SyntaxError) as err:  #
                raise ValidationError(
                    self.env._(
                        "The value of parameter '%(code)s' must be a valid Python literal.",  #
                        code=value.code,
                    )
                ) from err

    def write(self, vals):
        res = super().write(vals)
        for value in self:
            value.rule_parameter_id._invalidate_parameter_cache()  #
        return res