# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    reminder_user_allow = fields.Boolean(
        related="company_id.timesheet_mail_employee_allow",
        readonly=False,
        string="Employee Reminder",
    )
    reminder_user_delay = fields.Integer(
        related="company_id.timesheet_mail_employee_delay",
        readonly=False,
        string="Employee Reminder Delay",
    )
    reminder_user_interval = fields.Selection(
        related="company_id.timesheet_mail_employee_interval",
        readonly=False,
        string="Employee Reminder Frequency",
    )
    reminder_allow = fields.Boolean(
        related="company_id.timesheet_mail_allow",
        readonly=False,
        string="Approver Reminder",
    )
    reminder_delay = fields.Integer(
        related="company_id.timesheet_mail_delay",
        readonly=False,
        string="Approver Reminder Delay",
    )
    reminder_interval = fields.Selection(
        related="company_id.timesheet_mail_interval",
        readonly=False,
        string="Approver Reminder Frequency",
    )
    timesheet_min_duration = fields.Integer(
        string="Minimal Duration",
        default=15,
        config_parameter="timesheet_grid.timesheet_min_duration",
        help="Minimum minutes recorded when stopping a live timesheet timer.",
    )
    timesheet_rounding = fields.Integer(
        string="Round up",
        default=15,
        config_parameter="timesheet_grid.timesheet_rounding",
        help="Round live timer durations upward to multiples of this many minutes.",
    )
    group_timesheet_assistant = fields.Boolean(
        string="Timesheets Assistant",
        implied_group="timesheet_grid.group_timesheet_assistant",
        help="Enable activity rules and the Timesheets Assistant link in the systray.",
    )
