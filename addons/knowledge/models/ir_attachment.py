# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.model
    def _can_bypass_rights_on_media_dialog(self, **attachment_data):
        res_model = attachment_data.get("res_model")
        res_id = attachment_data.get("res_id")
        if res_model == "knowledge.article" and res_id:
            article = self.env["knowledge.article"].browse(int(res_id)).exists()
            if article and article.user_can_write:
                return True
        return super()._can_bypass_rights_on_media_dialog(**attachment_data)
