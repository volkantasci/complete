# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompletePlmStage(models.Model):
    _name = "complete.plm.stage"
    _description = "PLM Engineering Change Stage"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    folded = fields.Boolean(string="Folded in Kanban")
    allow_apply = fields.Boolean(
        string="Allow Applying Changes",
        help="Engineering changes in this stage may promote their staging BoM into production.",
    )
    final_stage = fields.Boolean(
        string="Final Stage",
        help="Marks terminal stages such as Applied or Rejected.",
    )
    approval_group_id = fields.Many2one(
        comodel_name="res.groups",
        string="Required Approval Group",
        help="If set, only members of this group may apply changes from this stage.",
    )
