# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    hr_referral_level_id = fields.Many2one(
        "hr.referral.level",
        string="Referral Level",
        groups="hr_recruitment.group_hr_recruitment_user",
        copy=False,
    )
    hr_referral_onboarding_page = fields.Boolean(
        string="Referral Onboarding Completed",
        groups="hr_recruitment.group_hr_recruitment_user",
        copy=False,
    )
    referral_point_ids = fields.One2many(
        "hr.referral.points", "ref_user_id", string="Referral Points"
    )

    def action_complete_onboarding(
        self, complete,
    ):
        self.sudo().write({"hr_referral_onboarding_page": bool(complete)})
        return True

    def _clean_responsibles(
        self,
    ):
        group = self.env.ref(
            "hr_referral.group_hr_referral_reward_responsible_user",
            raise_if_not_found=False,
        )
        if not group:
            return
        rewards = self.env["hr.referral.reward"].sudo().with_context(active_test=False)
        for user in self:
            if not rewards.search_count([("gift_manager_id", "=", user.id)]):
                user.sudo().write({"group_ids": [Command.unlink(group.id)]})

    def upgrade_level(self):
        self.ensure_one()
        user = self.sudo()
        Level = self.env["hr.referral.level"].sudo()
        levels = Level.search([], order="points, id")
        if not levels:
            return False
        current = user.hr_referral_level_id or levels[0]
        next_level = levels.filtered(
            lambda level: (level.points, level.id) > (current.points, current.id)
        )[:1]
        if not next_level:
            return False
        earned = sum(
            self.env["hr.referral.points"]
            .sudo()
            .search(
                [
                    ("ref_user_id", "=", user.id),
                    ("hr_referral_reward_id", "=", False),
                ]
            )
            .mapped("points")
        )
        if earned >= next_level.points:
            user.write({"hr_referral_level_id": next_level.id})
            return True
        return False
