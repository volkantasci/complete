# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class KnowledgeArticleStage(models.Model):
    _name = "knowledge.article.stage"
    _description = "Knowledge Stage"
    _order = "parent_id, sequence, id"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", default=1)
    fold = fields.Boolean(string="Folded", default=False)
    parent_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Owner Article",
        required=True,
        ondelete="cascade",
        index=True,
    )
