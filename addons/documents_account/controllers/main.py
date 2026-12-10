# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.documents.controllers import documents as base_docs_ctrl
from odoo.http import route


class HubAccountDocumentsController(base_docs_ctrl.CompleteDocumentsController):
    def _get_document_inline_payload(self, doc, is_download):
        if not is_download and doc.has_embedded_pdf:
            extracted = doc._extract_pdf_from_xml()
            if extracted:
                stem = (doc.name or "invoice").replace('"', "").rsplit(".", 1)[0]
                return extracted, "application/pdf", f"{stem}.pdf"
        payload = super()._get_document_inline_payload(doc, is_download)
        return payload

    @route()
    def documents_content(self, access_token, download=False, **kwargs):
        response = super().documents_content(access_token, download=download, **kwargs)
        return response
