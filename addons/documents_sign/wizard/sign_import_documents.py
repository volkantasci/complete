# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as of
from odoo import models
from odoo.exceptions import UserError

_DOC_MODEL = "documents.document"


class HubSignImportDocuments(models.TransientModel):
    _name = "sign.import.documents"
    _description = "Select a Document to Import and Sign"

    selected_document = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Select a Document",
        required=True,
        domain=(
            "[('type', '=', 'binary'), ('shortcut_document_id', '=', False), "
            "('mimetype', '=', 'application/pdf')]"
        ),
    )

    def action_import_and_create(self) -> dict:
        self.ensure_one()
        chosen = self.selected_document
        if not chosen:
            raise UserError(self.env._("Choose a PDF file from Documents before continuing."))
        sign_folder = self.env.ref("documents_sign.document_sign_folder", raise_if_not_found=False)
        return chosen.document_sign_create_sign_template(folder=sign_folder)
