# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrRecruitmentStage(models.Model):
    _inherit = "hr.recruitment." "stage"

    points = fields.Integer(string="Points", default=0)
    use_in_referral = fields.Boolean(string="Show to Referrer", default=False)
