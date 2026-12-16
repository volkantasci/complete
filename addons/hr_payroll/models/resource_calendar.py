# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class ResourceCalendarAttendance(models.Model):  #
    _inherit = "resource.calendar.attendance"  #

    category_options_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "resource_calendar_attendance_category_rel",  #
        "attendance_id",
        "category_id",
        string="Payroll Options",
    )


class ResourceCalendarLeaves(models.Model):  #
    _inherit = "resource.calendar.leaves"  #

    category_options_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "resource_calendar_leaves_category_rel",  #
        "leave_id",
        "category_id",
        string="Payroll Options",
    )


class HrTimeRule(models.Model):  #
    _inherit = "hr.time.rule"

    premium_pay_category_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_time_rule_category_rel",
        "time_rule_id",
        "category_id",
        string="Premium Pay Categories",  #
    )
