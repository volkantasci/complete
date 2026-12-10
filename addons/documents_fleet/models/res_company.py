# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


class HubFleetCompany(models.Model):
    _inherit = "res.company"

    documents_fleet_settings = of.Boolean(
        string="Centralize Fleet Files",
        default=True,
    )
    documents_fleet_folder = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Fleet Workspace",
        check_company=True,
        compute="_compute_documents_fleet_folder",
        store=True,
        readonly=False,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
    )
    documents_fleet_tags = of.Many2many(
        comodel_name="documents.tag",
        relation="documents_fleet_tags_table",
        column1="company_id",
        column2="tag_id",
        string="Fleet Tags",
    )

    @api.depends("documents_fleet_settings")
    def _compute_documents_fleet_folder(self) -> None:
        seeded = self.env.ref("documents_fleet.document_fleet_folder", raise_if_not_found=False)
        self._reset_default_documents_folder_id(
            "documents_fleet_settings", "documents_fleet_folder", seeded
        )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return [
            "|",
            "&",
            ("documents_fleet_settings", "=", True),
            ("documents_fleet_folder", "in", list(folder_ids)),
        ] + list(base_dom)


class HubFleetConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_fleet_settings = of.Boolean(
        related="company_id.documents_fleet_settings",
        readonly=False,
        string="Fleet",
    )
    documents_fleet_folder = of.Many2one(
        related="company_id.documents_fleet_folder",
        readonly=False,
        string="Fleet Documents Folder",
    )
    documents_fleet_tags = of.Many2many(
        related="company_id.documents_fleet_tags",
        readonly=False,
        string="Fleet Documents Tags",
    )
