# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields, models


class HrReferralAlert(
    models.Model,
):
    _name = "hr.referral.alert"
    _description = "Employee Referral Alert"
    _order = "id desc"

    name = fields.Char(string="Message", required=True)
    onclick = fields.Selection(
        selection=[
            ("no", "No action"),
            ("all_jobs", "Open all jobs"),
            ("url", "Open a custom URL"),
        ],
        string="Click Action",
        required=True,
        default="no",
    )
    url = fields.Char(string="URL")
    date_from = fields.Date(string="Start Date")
    date_to = fields.Date(string="End Date")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    dismissed_user_ids = fields.Many2many(
        "res.users",
        relation="hr_referral_alert_users_rel",
        column1="alert_id",
        column2="user_id",
        string="Dismissed by",
    )

    def action_dismiss(self):
        self.ensure_one()
        self.write({"dismissed_user_ids": [Command.link(self.env.user.id)]})
        return True

    def write(self, vals):
        manager = self.env.user.has_group("hr_referral.group_hr_referral_manager")
        if set(vals) == {"dismissed_user_ids"} and not manager:
            return super(HrReferralAlert, self.sudo()).write(vals)
        return super().write(vals)

    def action_open_send_mail_wizard(self):
        self.ensure_one()
        users = self.env["res.users"].sudo().search(
            [
                ("share", "=", False),
                ("company_ids", "in", self.env.companies.ids),
            ]
        )
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Alert by Email"),
            "res_model": "hr.referral.alert.mail.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_user_ids": [Command.set(users.ids)],
                "default_subject": self.name,
            },
        }
        return action
