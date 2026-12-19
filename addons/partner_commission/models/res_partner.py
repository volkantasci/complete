# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResPartnerGrade(models.Model):
    _inherit = "res.partner.grade"

    default_commission_plan_id = fields.Many2one(comodel_name="commission.plan",
        string="Default Commission Plan",
    )


class ResPartner(models.Model):
    _inherit = "res.partner"

    commission_plan_id = fields.Many2one(comodel_name="commission.plan",
        string="Commission Plan",
        tracking=True,
    )

    @api.onchange("grade_id")
    def _onchange_grade_id(self):
        default_plan = self.grade_id.default_commission_plan_id
        self.commission_plan_id = default_plan
