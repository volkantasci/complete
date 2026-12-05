# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class SocialPostImage(models.Model):
    _name = "social.post.image"
    _description = "Social Post Image"
    _order = "sequence, id"

    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Attachment",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sequence = fields.Integer("Sequence", default=10)
    name = fields.Char(related="attachment_id.name", readonly=False)
    raw = fields.Binary(related="attachment_id.raw", readonly=False)
    mimetype = fields.Char(related="attachment_id.mimetype", readonly=True)
    file_size = fields.Integer(related="attachment_id.file_size", readonly=True)

    def _check_attachment_access(self, operation="read"):
        attachments = self.mapped("attachment_id")
        if attachments:
            attachments.check_access(operation)

    def read(self, fields=None, load="_classic_read"):
        self._check_attachment_access("read")
        return super().read(fields=fields, load=load)

    def write(self, vals):
        if {"name", "raw"} & set(vals):
            self._check_attachment_access("write")
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        Attachment = self.env["ir.attachment"]
        for vals in vals_list:
            if not vals.get("attachment_id") and vals.get("raw"):
                att_vals = {
                    "name": vals.pop("name", "image.png"),
                    "raw": vals.pop("raw"),
                    "res_model": "social.post.image",
                }
                if vals.get("mimetype"):
                    att_vals["mimetype"] = vals.pop("mimetype")
                att = Attachment.create(att_vals)
                vals["attachment_id"] = att.id
        return super().create(vals_list)
