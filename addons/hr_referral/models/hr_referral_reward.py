# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class HrReferralReward(
    models.Model,
):
    _name = "hr.referral.reward"
    _description = "Employee Referral Reward"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "sequence, id"
    _mail_post_access = "read"

    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(string="Active", default=True)
    name = fields.Char(string="Name", required=True, translate=True)
    cost = fields.Integer(string="Points Cost", required=True, tracking=True)
    awarded_employees = fields.Integer(
        string="Awarded Employees", compute="_compute_awarded_employees"
    )
    points_missing = fields.Integer(
        string="Points Missing", compute="_compute_points_missing"
    )
    description = fields.Html(string="Description", required=True, translate=True)
    gift_manager_id = fields.Many2one(
        "res.users",
        string="Gift Responsible",
        tracking=True,
        domain=lambda self: [
            (
                "all_group_ids",
                "in",
                [
                    self.env.ref(
                        "hr_referral.group_hr_recruitment_referral_user"
                    ).id
                ],
            )
        ],
    )
    gift_manager_image = fields.Image(
        related="gift_manager_id.image_1024", string="Gift Responsible Image"
    )
    image = fields.Binary(string="Image", attachment=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    is_gift_manager = fields.Boolean(
        string="Is Gift Manager", compute="_compute_is_gift_manager"
    )

    def _compute_awarded_employees(
        self,
    ):
        groups = self.env["hr.referral.points"].sudo()._read_group(
            [("hr_referral_reward_id", "in", self.ids)],
            ["hr_referral_reward_id"],
            ["__count"],
        )
        counts = {reward.id: count for reward, count in groups}
        for reward in self:
            reward.awarded_employees = counts.get(reward.id, 0)

    def _available_points_in_company(self, company):
        points = self.env["hr.referral.points"].sudo().search(
            [
                ("ref_user_id", "=", self.env.uid),
                ("company_id", "=", company.id),
            ]
        )
        return sum(points.mapped("points"))

    def _compute_points_missing(
        self,
    ):
        for reward in self:
            company = reward.company_id or self.env.company
            reward.points_missing = reward.cost - self._available_points_in_company(
                company
            )

    @api.depends("gift_manager_id")
    @api.depends_context("uid")
    def _compute_is_gift_manager(
        self,
    ):
        has_group = self.env.user.has_group(
            "hr_referral.group_hr_referral_reward_responsible_user"
        )
        for reward in self:
            reward.is_gift_manager = (
                has_group or reward.gift_manager_id == self.env.user
            )

    def buy(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        available = self._available_points_in_company(company)
        if available < self.cost:
            raise UserError(
                self.env._(
                    "You have %(available)s points available in %(company)s, "
                    "but this reward requires %(cost)s points.",
                    available=available,
                    company=company.name,
                    cost=self.cost,
                )
            )
        self.env["hr.referral.points"].sudo().create(
            {
                "points": -self.cost,
                "hr_referral_reward_id": self.id,
                "ref_user_id": self.env.uid,
                "company_id": company.id,
            }
        )
        if self.gift_manager_id:
            activity = self.sudo()
            activity.activity_schedule(
                act_type_xmlid="mail.mail_activity_data_todo",
                user_id=self.gift_manager_id.id,
                summary=self.env._("Prepare reward: %(reward)s", reward=self.name),
                note=self.env._(
                    "%(user)s redeemed %(reward)s and needs it prepared.",
                    user=self.env.user.name,
                    reward=self.name,
                ),
            )
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_get_employee_awarded(
        self,
    ):
        self.ensure_one()
        view = self.env.ref(
            "hr_referral.hr_referral_points_view_tree", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Awarded Employees"),
            "res_model": "hr.referral.points",
            "view_mode": "list,form",
            "views": [(view.id, "list"), (False, "form")] if view else False,
            "domain": [("hr_referral_reward_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_buy_view(
        self,
    ):
        self.ensure_one()
        view = self.env.ref(
            "hr_referral.hr_referral_view_form_reward_purchase_dialog"
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Confirm Reward Purchase"),
            "res_model": "hr.referral.reward",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {"create": False},
        }

    @api.model
    def _add_gift_manager_group(self, users):
        group = self.env.ref(
            "hr_referral.group_hr_referral_reward_responsible_user",
            raise_if_not_found=False,
        )
        if group and users:
            users.sudo().write({"group_ids": [Command.link(group.id)]})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self._add_gift_manager_group(records.mapped("gift_manager_id"))
        return records

    def write(self, vals):
        old_managers = self.mapped("gift_manager_id")
        result = super().write(vals)
        if "gift_manager_id" in vals:
            new_managers = self.mapped("gift_manager_id")
            self._add_gift_manager_group(new_managers - old_managers)
            removed = old_managers - new_managers
            if removed:
                removed._clean_responsibles()
        return result
