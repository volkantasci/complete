# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrReferralLevel(
    models.Model,
):
    _name = "hr.referral.level"
    _description = "Employee Referral Level"
    _order = "points"

    name = fields.Char(string="Name", required=True, translate=True)
    points = fields.Integer(string="Points", required=True)
    image = fields.Binary(string="Image", required=True, attachment=True)
