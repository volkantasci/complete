# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HubApprovalsCompany(models.Model):
    _inherit = "res.company"

    documents_approvals_settings = fields.Boolean(
        string="Centralize Approvals Files",
        default=True,
    )
    approvals_folder_id = fields.Many2one(
        comodel_name="documents.document",
        string="Approvals Workspace",
        check_company=True,
        compute="_compute_approvals_folder_id",
        store=True,
        readonly=False,
        domain="[('type', '=', 'folder'), ('shortcut_document_id', '=', False)]",
    )
    approvals_tag_ids = fields.Many2many(
        comodel_name="documents.tag",
        relation="approvals_tags_rel",
        column1="company_id",
        column2="tag_id",
        string="Approvals Tags",
    )

    @api.depends("documents_approvals_settings")
    def _compute_approvals_folder_id(self) -> None:
        seeded = self.env.ref(
            "documents_approvals.document_approvals_folder", raise_if_not_found=False
        )
        self._reset_default_documents_folder_id(
            "documents_approvals_settings", "approvals_folder_id", seeded
        )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return [
            "|",
            "&",
            ("documents_approvals_settings", "=", True),
            ("approvals_folder_id", "in", list(folder_ids)),
        ] + list(base_dom)


class HubApprovalsConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_approvals_settings = fields.Boolean(
        related="company_id.documents_approvals_settings",
        readonly=False,
        string="Approvals",
    )
    approvals_folder_id = fields.Many2one(
        related="company_id.approvals_folder_id",
        readonly=False,
        string="Approvals Documents Folder",
    )
    approvals_tag_ids = fields.Many2many(
        related="company_id.approvals_tag_ids",
        readonly=False,
        string="Approvals Documents Tags",
    )
