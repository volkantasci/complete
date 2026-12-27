# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import ValidationError  #


class HrSalaryRuleCategory(models.Model):  #
    _name = "hr.salary.rule.category"  #
    _description = "Salary Rule Category"  #
    _order = "code, id"

    name = fields.Char(required=True, translate=True)  #
    code = fields.Char(required=True)  #
    parent_id = fields.Many2one(
        "hr.salary.rule.category",
        string="Parent Category",
        index=True,
        ondelete="restrict",
    )
    children_ids = fields.One2many(  #
        "hr.salary.rule.category", "parent_id", string="Child Categories"  #
    )
    note = fields.Html()
    country_id = fields.Many2one("res.country", string="Country")  #
    salary_rule_ids = fields.Many2many(  #
        "hr.salary.rule",
        "hr_salary_rule_category_rel",  #
        "category_id",
        "salary_rule_id",
        compute="_compute_salary_rule_ids",  #
        string="Salary Rules",
    )
    optional_on_work_entry_type_ids = fields.Many2many(  #
        "hr.work.entry.type",
        "hr_work_entry_type_category_rel",  #
        "category_id",
        "work_entry_type_id",
        string="Optional On Work Entry Types",  #
        help="Work entry types that may attach this category as a payroll option.",  #
    )
    is_premium_pay = fields.Boolean(  #
        string="Premium Pay",
        help="Category carrying supplemental hourly, daily, or percentage bonuses.",  #
    )
    parent_is_premium_pay = fields.Boolean(  #
        related="parent_id.is_premium_pay", string="Parent Is Premium Pay"  #
    )
    premium_amount_per_hour = fields.Float(  #
        string="Premium Amount / Hour", digits="Payroll Rate"  #
    )
    premium_amount_per_day = fields.Float(  #
        string="Premium Amount / Day", digits="Payroll Rate"  #
    )
    premium_percentage_hourly_rate = fields.Float(  #
        string="Premium Percentage Of Hourly Rate", digits="Payroll Rate"  #
    )
    premium_currency_id = fields.Many2one(  #
        "res.currency",
        compute="_compute_premium_currency_id",  #
        string="Premium Currency",  #
    )
    active = fields.Boolean(default=True)  #

    @api.depends("country_id")  #
    def _compute_premium_currency_id(self):  #
        company = self.env.company  #
        for category in self:  #
            currency = False
            if category.country_id:  #
                company = self.env["res.company"].search(  #
                    [("country_id", "=", category.country_id.id)], limit=1  #
                ) or company  #
            if company:  #
                currency = company.currency_id  #
            category.premium_currency_id = currency  #

    _code_active_uniq = models.UniqueIndex(  #
        "(code) WHERE (active IS TRUE)",  #
        "Active salary rule categories must have unique codes.",  #
    )

    def _compute_salary_rule_ids(self):  #
        rules = self.env["hr.salary.rule"].with_context(active_test=False)  #
        for category in self:
            category.salary_rule_ids = rules.search(  #
                [("category_ids", "in", category.ids)]  #
            )

    @api.constrains("parent_id")
    def _check_parent_id(self):
        for category in self:
            visited = {category.id}
            current = category.parent_id
            while current:
                if current.id in visited:
                    raise ValidationError(
                        self.env._("The category hierarchy cannot contain cycles.")  #
                    )
                visited.add(current.id)
                current = current.parent_id

    def _get_codes_with_ancestors(self):  #
        """Map each category to the codes of itself and all its ancestors."""  #
        result = {}
        for category in self:
            codes = [category.code]
            parent = category.parent_id
            seen = {category.id}
            while parent and parent.id not in seen:  #
                codes.append(parent.code)
                seen.add(parent.id)
                parent = parent.parent_id
            result[category.code] = codes
        return result

    def _sum_salary_rule_category(self, localdict, amount):  #
        """Credit the given amount to this category and every ancestor."""  #
        categories = localdict.setdefault("categories", {})  #
        codes = self._get_codes_with_ancestors()  #
        for category in self:
            for code in codes.get(category.code, [category.code]):  #
                categories[code] = categories.get(code, 0.0) + amount  #
        return True

    def _get_seized_categories(self):  #
        """Categories currently referenced by at least one salary rule."""  #
        rules = self.env["hr.salary.rule"].search([("category_ids", "in", self.ids)])  #
        return rules.mapped("category_ids")  #

    def action_open_salary_rules(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Salary Rules"),  #
            "res_model": "hr.salary.rule",  #
            "view_mode": "list,form",
            "domain": [("category_ids", "in", [self.id])],  #
            "context": {"default_category_ids": [self.id]},  #
        }
