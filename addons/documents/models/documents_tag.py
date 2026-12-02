# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteDocumentsTag(models.Model):
    _name = "documents.tag"
    _description = "Document Categorization Tag"
    _order = "sequence, name, id"

    name = fields.Char(string="Tag Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string="Color Index", default=1)
    document_ids = fields.Many2many(
        "documents.document",
        "documents_document_tag_rel",
        "tag_id",
        "document_id",
        string="Tagged Documents",
    )

    _unique_name = models.Constraint(
        "unique(name)",
        "Document tag names must be unique.",
    )

    @api.ondelete(at_uninstall=False)
    def _guard_server_action_tags(self):
        srv_actions = (
            self.env["ir.actions.server"].sudo().search([("usage", "=", "documents_embedded")])
        )
        for tag in self:
            for act in srv_actions:
                if (
                    act.code
                    and str(tag.id) in act.code
                    and ("documents.tag" in act.code or (tag.name and tag.name in act.code))
                ):
                    raise UserError(
                        _(
                            "Tag '%s' is referenced by pinned action '%s' and cannot be deleted.",
                            tag.name,
                            act.name,
                        )
                    )
