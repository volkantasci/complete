# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class HubProjectSignDocument(models.Model):
    _inherit = "documents.document"

    @api.model
    def _embed_sign_on_project_folders(self) -> None:
        sign_action = self.env.ref(
            "documents_sign.ir_actions_server_create_sign_template_direct",
            raise_if_not_found=False,
        )
        root = self.env.ref("documents_project.document_project_folder", raise_if_not_found=False)
        if not (sign_action and root):
            return
        targets = root | self.env["project.project"].sudo().with_context(active_test=False).search(
            [("documents_folder_id", "!=", False)]
        ).mapped("documents_folder_id")
        targets._embed_action(sign_action.id)


class HubProjectSignAttachment(models.Model):
    _inherit = "ir.attachment"

    def get_documents_operation_add_destination(self):
        self.ensure_one()
        if self.res_model == "sign.request" and self.res_id:
            req = self.env["sign.request"].sudo().browse(self.res_id).exists()
            ref = req.reference_doc if req else False
            if ref and ref.exists():
                if ref._name == "project.project" and ref.documents_folder_id:
                    return ref.documents_folder_id.id
                if ref._name == "project.task" and ref.project_id.documents_folder_id:
                    return ref.project_id.documents_folder_id.id
        fallback = super().get_documents_operation_add_destination()
        return fallback
