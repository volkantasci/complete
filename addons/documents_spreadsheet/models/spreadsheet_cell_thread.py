# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo import fields as of
from odoo.exceptions import AccessError

_THREAD_MODEL = "spreadsheet.cell.thread"
_DOC_MODEL = "documents.document"
_TPL_MODEL = "spreadsheet.template"


class CellThreadDocumentLink(models.Model):
    _inherit = _THREAD_MODEL

    document_id = of.Many2one(
        _DOC_MODEL,
        string="Document",
        readonly=True,
        ondelete="cascade",
        index=True,
    )
    template_id = of.Many2one(
        _TPL_MODEL,
        string="Spreadsheet Template",
        readonly=True,
        ondelete="cascade",
        index=True,
    )

    @api.model
    def _get_record_fields(self) -> tuple[str, ...]:
        return (*super()._get_record_fields(), "document_id", "template_id")

    def _assert_document_thread_edit(self, doc) -> None:
        if self.env.su or self.env.user.has_group("documents.group_documents_manager"):
            return
        if doc and doc.with_user(self.env.user).user_permission != "edit":
            raise AccessError(
                _(
                    "Editor permission on '%s' is required to work with its comment threads.",
                    doc.name,
                )
            )

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        doc_env = self.env[_DOC_MODEL].sudo()
        for vals in vals_list:
            if vals.get("document_id"):
                self._assert_document_thread_edit(doc_env.browse(vals["document_id"]).exists())
        return super().create(vals_list)

    def write(self, vals: dict) -> bool:
        for thread in self:
            if thread.document_id:
                thread._assert_document_thread_edit(thread.document_id)
        return super().write(vals)
