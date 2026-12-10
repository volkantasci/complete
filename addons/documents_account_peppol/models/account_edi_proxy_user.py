# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, models

_DOC_MODEL = "documents.document"


class HubPeppolEdiProxyUser(models.Model):
    _inherit = "account_edi_proxy_client.user"

    def _peppol_import_invoice(self, attachment, peppol_state, uuid, journal=None):
        self.ensure_one()
        company = self.company_id
        route_to_docs = (
            company.peppol_reception_mode == "documents"
            and company._peppol_allows_document_reception()
        )
        if not route_to_docs:
            parent_outcome = super()._peppol_import_invoice(
                attachment, peppol_state, uuid, journal=journal
            )
            return parent_outcome
        folder = company.documents_account_peppol_folder_id or self.env.ref(
            "documents.document_finance_folder", raise_if_not_found=False
        )
        doc_vals = {
            "name": attachment.name or f"peppol_{uuid}.xml",
            "type": "binary",
            "attachment_id": attachment.id,
            "folder_id": folder.id if folder else False,
            "company_id": company.id,
            "owner_id": False,
            "tag_ids": [Command.set(company.documents_account_peppol_tag_ids.ids)],
        }
        created_doc = (
            self.env[_DOC_MODEL]
            .sudo()
            .with_context(no_document=True, documents_skip_audit=True)
            .create(doc_vals)
        )
        created_doc.message_post(
            body=self.env._(
                "Received through Peppol network (UUID: %(msg_uuid)s, source: Peppol).",
                msg_uuid=uuid,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return {"uuid": uuid}
