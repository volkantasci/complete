# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrReferralPoints(
    models.Model,
):
    _name = "hr.referral.points"
    _description = "Employee Referral Points"
    _rec_name = "points"

    applicant_id = fields.Many2one(
        "hr.applicant", string="Applicant", index=True, ondelete="cascade"
    )
    applicant_name = fields.Char(
        related="applicant_id.partner_name", string="Applicant Name"
    )
    points = fields.Integer(string="Points")
    hr_referral_reward_id = fields.Many2one(
        "hr.referral.reward", string="Reward", ondelete="set null"
    )
    ref_user_id = fields.Many2one(
        "res.users", string="Referrer", required=True, index=True, ondelete="cascade"
    )
    stage_id = fields.Many2one(
        "hr.recruitment.stage",
        string="Stage",
        index="btree_not_null",
        ondelete="set null",
    )
    sequence_stage = fields.Integer(
        related="stage_id.sequence", string="Stage Sequence"
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )

    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.points}"

    def _invalidate_referral_caches(self):
        self.env["hr.applicant"].sudo().invalidate_model(
            ["earned_points", "referral_points_ids"]
        )
        self.env["hr.referral.reward"].sudo().invalidate_model(
            ["awarded_employees", "points_missing"]
        )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._invalidate_referral_caches()
        return records

    def write(self, vals):
        result = super().write(vals)
        self._invalidate_referral_caches()
        return result

    def unlink(self):
        result = super().unlink()
        self.env["hr.applicant"].sudo().invalidate_model(
            ["earned_points", "referral_points_ids"]
        )
        self.env["hr.referral.reward"].sudo().invalidate_model(
            ["awarded_employees", "points_missing"]
        )
        return result
