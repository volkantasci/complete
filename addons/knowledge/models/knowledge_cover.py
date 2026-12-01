# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class KnowledgeCover(models.Model):
    _name = "knowledge.cover"
    _description = "Knowledge Cover"

    attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="Cover Attachment",
        required=True,
        ondelete="cascade",
    )
    article_ids = fields.One2many(
        comodel_name="knowledge.article",
        inverse_name="cover_image_id",
        string="Articles Using Cover",
    )
    attachment_url = fields.Char(
        string="Cover URL",
        compute="_compute_attachment_url",
        store=True,
    )

    @api.depends("attachment_id", "attachment_id.url", "attachment_id.access_token")
    def _compute_attachment_url(self):
        for cover in self:
            attachment = cover.attachment_id.sudo()
            if not attachment:
                cover.attachment_url = False
            elif attachment.url:
                cover.attachment_url = attachment.url
            else:
                token = attachment.access_token
                if not token:
                    token = attachment.generate_access_token()[0]
                cover.attachment_url = f"/web/image/{attachment.id}?access_token={token}"

    @api.model_create_multi
    def create(self, vals_list):
        covers = super().create(vals_list)
        for cover in covers:
            attachment = cover.attachment_id.sudo()
            if attachment and not attachment.res_model and not attachment.res_id:
                attachment.write(
                    {
                        "res_model": self._name,
                        "res_id": cover.id,
                    }
                )
            elif attachment and attachment.res_model == "knowledge.cover" and not attachment.res_id:
                attachment.write({"res_id": cover.id})
        return covers

    @api.autovacuum
    def _gc_unused_covers(self):
        unused = self.sudo().with_context(active_test=False).search([("article_ids", "=", False)])
        if unused:
            unused.unlink()
