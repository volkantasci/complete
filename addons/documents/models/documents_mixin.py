# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


class CompleteDocumentsMixin(models.AbstractModel):
    _name = "documents.mixin"
    _description = "Documents Record Centralization Mixin"

    document_count = fields.Integer(string="Documents Count", compute="_calc_linked_doc_count")

    def _calc_linked_doc_count(self):
        doc_model = self.env["documents.document"]
        for rec in self:
            rec.document_count = doc_model.search_count(
                [("res_model", "=", rec._name), ("res_id", "=", rec.id)]
            )

    def action_open_documents(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Documents"),
            "res_model": "documents.document",
            "view_mode": "kanban,list,activity",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
            },
        }
