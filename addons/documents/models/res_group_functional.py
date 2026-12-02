# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteFunctionalGroup(models.Model):
    _name = "res.group.functional"
    _description = "Documents Functional Sharing Group"
    _order = "name, id"

    name = fields.Char(string="Group Name", required=True, translate=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    user_ids = fields.Many2many(
        "res.users",
        "res_group_functional_users_rel",
        "group_id",
        "user_id",
        string="Members",
    )
    partner_ids = fields.Many2many(
        "res.partner",
        "res_group_functional_partners_rel",
        "group_id",
        "partner_id",
        string="Contacts",
    )
