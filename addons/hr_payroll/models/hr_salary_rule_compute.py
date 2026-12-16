# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.tools.safe_eval import safe_eval  #


class HrSalaryRuleCompute(models.Model):  #
    _inherit = "hr.salary.rule"

    def _satisfy_condition(self, localdict):  #
        """Return whether the rule applies for the current evaluation context."""  #
        self.ensure_one()
        if self.condition_select == "none":  #
            return True
        if self.condition_select == "property_input":  #
            inputs = localdict.get("inputs") or {}  #
            input_records = localdict.get("input_records") or {}  #
            if self.code in input_records:  #
                return True
            return bool(inputs.get(self.code))  #
        if self.condition_select == "domain":  #
            domain = safe_eval(self.condition_domain or "[]", dict(localdict))  #
            if domain is True:
                return True
            if domain is False:
                return False
            version = localdict.get("version")  #
            if not version:
                return False
            matched = self.env["hr.version"].sudo().search(domain or [])  #
            return version in matched
        if self.condition_select == "python":  #
            code = (self.condition_python or "True").strip()  #
            ctx = dict(localdict)
            if "result" in code and "=" in code:  #
                safe_eval(code, ctx, mode="exec")  #
                return bool(ctx.get("result"))  #
            return bool(safe_eval(code, ctx))  #
        return True

    def _compute_rule(self, localdict):  #
        """Evaluate the rule amount and record it in the local dictionary."""  #
        self.ensure_one()
        amount = 0.0
        if self.amount_select == "fix":  #
            amount = self.amount_fix
        elif self.amount_select == "percentage":  #
            base = 0.0
            if self.amount_percentage_base:  #
                base = safe_eval(self.amount_percentage_base, dict(localdict)) or 0.0  #
            amount = base * self.amount_percentage / 100.0  #
        elif self.amount_select == "property_input":  #
            input_records = localdict.get("input_records") or {}  #
            records = input_records.get(self.code) or self.env["hr.payslip.input"]  #
            amount = sum(records.mapped("amount"))  #
        elif self.amount_select == "code":  #
            code = (self.amount_python_compute or "0").strip()  #
            ctx = dict(localdict)
            if "result" in code and "=" in code:  #
                safe_eval(code, ctx, mode="exec")  #
                amount = float(ctx.get("result") or 0.0)  #
            else:
                amount = float(safe_eval(code, ctx) or 0.0)  #
        # Expose the evaluated amount under the rule code so later rules can  #
        # reference it directly (for example a percentage rule based on BASIC).  #
        localdict[self.code] = amount
        result_rules = localdict.setdefault("result_rules", {})  #
        result_rules[self.code] = amount  #
        self.category_ids._sum_salary_rule_category(localdict, amount)  #
        return amount

    def _get_input_amount(self, localdict):  #
        """Sum of payslip input lines matching this rule's code."""  #
        self.ensure_one()
        inputs = localdict.get("inputs") or {}  #
        return inputs.get(self.code, 0.0)  #

    @api.model
    def _eval_rule_parameter(self, code, localdict=None, date_value=None):  #
        """Resolve an effective-dated rule parameter code for rule formulas."""  #
        return self.env["hr.rule.parameter"]._get_parameter_from_code(  #
            code, date=date_value
        )

    def _sync_properties_definition(self):  #
        """Propagate input-rule changes to every linked pay structure."""  #
        structures = self.env["hr.payroll.structure"]  #
        for rule in self:
            structures |= rule.struct_ids
        structures._sync_properties_to_definition()  #
        return True
