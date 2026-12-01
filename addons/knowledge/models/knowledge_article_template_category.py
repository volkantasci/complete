# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class KnowledgeArticleTemplateCategory(models.Model):
    _name = "knowledge.article.template.category"
    _description = "Article Template Category"
    _order = "sequence ASC, id ASC"

    name = fields.Char(string="Title", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", required=True, default=0)
