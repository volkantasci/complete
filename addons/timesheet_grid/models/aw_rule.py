# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AwRule(models.Model):
    _name = "aw.rule"
    _description = "Timesheets Assistant Rule"
    _order = "sequence, id"

    name = fields.Char(string="Rule Name", required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    regex = fields.Char(
        string="Match Pattern",
        required=True,
        help="Regular expression matched against captured window or tab titles.",
    )
    type = fields.Selection(
        selection=[
            ("app", "Application"),
            ("web", "Website"),
            ("meeting", "Meeting"),
            ("other", "Other"),
        ],
        string="Category",
        default="app",
    )
    template = fields.Char(string="Title Template")
    description = fields.Char(string="Subtitle Template")
    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Project",
        domain="[('allow_timesheets', '=', True)]",
    )
    task_id = fields.Many2one(
        comodel_name="project.task",
        string="Task",
        domain="[('project_id', '=?', project_id), ('allow_timesheets', '=', True)]",
    )
    always_active = fields.Boolean(
        string="Ignore Idle",
        default=False,
    )
    side_activity = fields.Boolean(
        string="Interruption",
        default=False,
    )
    threshold = fields.Integer(
        string="Minimum Seconds",
        default=60,
    )
    applies_to = fields.Selection(
        selection=[
            ("everyone", "Everyone"),
            ("departments", "Selected Departments"),
            ("private", "Private"),
        ],
        string="Visibility",
        default="everyone",
        required=True,
    )
    department_ids = fields.Many2many(
        comodel_name="hr.department",
        string="Departments",
    )
