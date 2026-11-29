# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteAppraisalScale(models.Model):
    _name = "complete.appraisal.scale"
    _description = "Performance Appraisal Rating Scale"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char()
    sequence = fields.Integer(default=10)
    score = fields.Float(string="Numeric Score", default=3.0)
    color = fields.Integer(default=0)
