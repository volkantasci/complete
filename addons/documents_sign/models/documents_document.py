# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, models
from odoo.exceptions import UserError, ValidationError

_DOC_MODEL = "documents.document"


def _is_pdf_document(doc) -> bool:
    if doc.type != "binary" or doc.shortcut_document_id or not doc.attachment_id:
        return False
    mime = (doc.mimetype or doc.attachment_id.mimetype or "").lower()
    fname = (doc.name or doc.attachment_id.name or "").lower()
    return mime == "application/pdf" or fname.endswith(".pdf")


class HubSignDocument(models.Model):
    _inherit = _DOC_MODEL

    def _get_sign_root_folder(self):
        return self.env.ref("documents_sign.document_sign_folder", raise_if_not_found=False)

    def _archive_except_sign_folder(self) -> None:
        sign_root = self._get_sign_root_folder()
        if sign_root and sign_root.id in self.ids:
            raise UserError(self.env._("The shared Sign root folder cannot be archived."))

    @api.ondelete(at_uninstall=False)
    def unlink_except_sign_folder(self) -> None:
        sign_root = self._get_sign_root_folder()
        if sign_root and sign_root.id in self.ids:
            raise UserError(self.env._("The shared Sign root folder cannot be deleted."))

    @api.constrains("company_id")
    def _check_no_company_on_sign_folder(self) -> None:
        sign_root = self._get_sign_root_folder()
        if sign_root and sign_root.id in self.ids and sign_root.company_id:
            raise ValidationError(
                self.env._("The shared Sign root folder must remain available to all companies.")
            )

    def _get_no_unlink_domain(self) -> list:
        parent_dom = super()._get_no_unlink_domain()
        sign_root = self._get_sign_root_folder()
        if not sign_root:
            return parent_dom
        return ["|", ("id", "=", sign_root.id)] + list(parent_dom)

    @api.model
    def _get_gc_clear_bin_domain(self) -> list:
        base_dom = list(super()._get_gc_clear_bin_domain())
        base_dom.extend(
            [
                "|",
                ("res_model", "=", False),
                ("res_model", "not in", ["sign.request", "sign.document"]),
            ]
        )
        return base_dom

    def write(self, vals):
        if "active" in vals and not vals["active"]:
            self._archive_except_sign_folder()
        result = super().write(vals)
        return result

    def document_sign_create_sign_template(self, folder=None) -> dict:
        if not self or any(not _is_pdf_document(rec) for rec in self):
            raise UserError(
                self.env._("Only standard PDF file documents can be sent for signature.")
            )
        sign_root = self._get_sign_root_folder()
        first_doc = self[:1]
        dest_folder = folder or first_doc.folder_id or sign_root
        merged_tags = self.mapped("tag_ids")
        template = self.env["sign.template"].create(
            {
                "name": first_doc.name,
                "folder_id": dest_folder.id if dest_folder else False,
                "documents_tag_ids": [Command.set(merged_tags.ids)],
                "source_document_ids": [Command.set(self.ids)],
            }
        )
        SignDoc = self.env["sign.document"]
        for seq_num, doc in enumerate(self, start=1):
            SignDoc.with_context(no_document=True).create(
                {
                    "template_id": template.id,
                    "attachment_id": doc.attachment_id.id,
                    "sequence": seq_num,
                }
            )
        client_action = template.go_to_custom_template(sign_directly_without_mail=True)
        return client_action
