# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrReferralOnboarding(
    models.Model,
):
    _name = "hr.referral.onboarding"
    _description = "Employee Referral Onboarding Slide"
    _order = "sequence, id"
    _rec_name = "text"

    sequence = fields.Integer(string="Sequence", default=10)
    text = fields.Text(string="Text", required=True, translate=True)
    image = fields.Binary(string="Image", required=True, attachment=True)
    company_id = fields.Many2one(
        "res.company", string="Company"
    )

    def action_relaunch_onboarding(
        self,
    ):
        companies = self.env.companies
        users = self.env["res.users"].sudo().search(
            [("share", "=", False), ("company_ids", "in", companies.ids)]
        )
        if users:
            users.write({"hr_referral_onboarding_page": False})
        return True
