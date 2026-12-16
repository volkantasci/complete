# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrWorkEntryType(models.Model):  #
    _inherit = "hr.work.entry.type"  #

    display_hours = fields.Boolean(string="Display Hours", default=True)  #
    round_days_type = fields.Selection(  #
        selection=[
            ("HALF-UP", "Half-Up"),
            ("UP", "Up"),
            ("DOWN", "Down"),
        ],
        string="Rounding Method",
        default="HALF-UP",
    )
    category_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_work_entry_type_rule_category_rel",  #
        "work_entry_type_id",
        "category_id",
        string="Salary Rule Categories",  #
    )
    optional_category_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_work_entry_type_category_rel",  #
        "work_entry_type_id",
        "category_id",
        string="Optional Salary Rule Categories",  #
    )
    is_extra_hours = fields.Boolean(  #
        compute="_compute_is_extra_hours", string="Is Extra Hours"  #
    )
    modified_by_user = fields.Boolean(default=False, readonly=True)  #

    @api.depends("code", "category_ids", "category_ids.code")  #
    def _compute_is_extra_hours(self):  #
        for work_entry_type in self:
            work_entry_type.is_extra_hours = (  #
                work_entry_type.code == "extra_hours"  #
                or any(category.code == "EXTRA_HOURS"  #
                       for category in work_entry_type.category_ids)  #
            )
