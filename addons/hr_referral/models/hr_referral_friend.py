# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrReferralFriend(
    models.Model,
):
    _name = "hr.referral.friend"
    _description = "Employee Referral Friend"
    _order = "id"

    name = fields.Char(string="Name", required=True, translate=True)
    position = fields.Selection(
        selection=[("front", "Front"), ("back", "Back")],
        string="Layering",
        required=True,
        default="back",
    )
    image = fields.Binary(string="Image", required=True, attachment=True)
    image_head = fields.Binary(string="Head Image", attachment=True)
    number_of_friends = fields.Integer(
        string="Number of Friends", compute="_compute_number_of_friends"
    )

    def _compute_number_of_friends(
        self,
    ):
        total = self.env["hr.referral.friend"].search_count([])
        for friend in self:
            friend.number_of_friends = total

    @api.model_create_multi
    def create(self, vals_list):
        cleaned = []
        for vals in vals_list:
            values = dict(vals)
            if values.get("image") and not values.get("image_head"):
                values["image_head"] = values["image"]
            cleaned.append(values)
        records = super().create(cleaned)
        self.env["hr.referral.friend"].invalidate_model(["number_of_friends"])
        return records

    def unlink(self):
        result = super().unlink()
        self.env["hr.referral.friend"].invalidate_model(["number_of_friends"])
        return result
