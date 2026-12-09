# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ProductDocument(models.Model):
    _inherit = "product.document"

    origin_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="Origin Attachment",
        ondelete="set null",
        index="btree_not_null",
        copy=False,
    )
    origin_res_model = fields.Char(
        string="Origin Model",
        related="origin_attachment_id.res_model",
        readonly=True,
    )
    origin_res_name = fields.Char(
        string="Origin Record",
        related="origin_attachment_id.res_name",
        readonly=True,
    )
