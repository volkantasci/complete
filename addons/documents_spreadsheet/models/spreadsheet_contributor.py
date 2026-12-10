# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_CONTRIB_MODEL = "spreadsheet.contributor"
_DOC_MODEL = "documents.document"


class SpreadsheetContributorLog(models.Model):
    _name = _CONTRIB_MODEL
    _description = "Spreadsheet Contributor"
    _rec_name = "user_id"
    _order = "last_update_date desc, id desc"

    _spreadsheet_user_unique = models.Constraint(
        "UNIQUE(document_id, user_id)",
        "Each user may appear only once per spreadsheet contributor list.",
    )

    document_id = of.Many2one(_DOC_MODEL, string="Spreadsheet", required=True, ondelete="cascade")
    user_id = of.Many2one("res.users", string="User", required=True, ondelete="cascade")
    last_update_date = of.Datetime(
        string="Last Updated",
        default=of.Datetime.now,
        required=True,
    )

    @api.model
    def _update(self, documents, user) -> None:
        if not documents or not user or not user.id or user._is_public():
            return
        stamp = of.Datetime.now()
        contrib_sudo = self.sudo()
        doc_ids = [doc.id for doc in documents if doc.id]
        if not doc_ids:
            return
        existing = contrib_sudo.search([("document_id", "in", doc_ids), ("user_id", "=", user.id)])
        seen = set(existing.mapped("document_id").ids)
        if existing:
            existing.write({"last_update_date": stamp})
        missing = [
            {"document_id": did, "user_id": user.id, "last_update_date": stamp}
            for did in doc_ids
            if did not in seen
        ]
        if missing:
            contrib_sudo.create(missing)
