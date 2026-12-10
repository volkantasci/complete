# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


class HubRecruitmentCompany(models.Model):
    _inherit = "res.company"

    documents_recruitment_settings = of.Boolean(
        string="Centralize Recruitment Files",
        default=True,
    )
    recruitment_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Recruitment Workspace",
        check_company=True,
        compute="_compute_recruitment_folder_id",
        store=True,
        readonly=False,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
    )
    recruitment_tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="recruitment_tags_rel",
        column1="company_id",
        column2="tag_id",
        string="Recruitment Tags",
    )

    @api.depends("documents_recruitment_settings")
    def _compute_recruitment_folder_id(self) -> None:
        seeded = self.env.ref(
            "documents_hr_recruitment.document_recruitment_folder", raise_if_not_found=False
        )
        self._reset_default_documents_folder_id(
            "documents_recruitment_settings", "recruitment_folder_id", seeded
        )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return [
            "|",
            "&",
            ("documents_recruitment_settings", "=", True),
            ("recruitment_folder_id", "in", list(folder_ids)),
        ] + list(base_dom)


class HubRecruitmentConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_recruitment_settings = of.Boolean(
        related="company_id.documents_recruitment_settings",
        readonly=False,
        string="Recruitment",
    )
    recruitment_folder_id = of.Many2one(
        related="company_id.recruitment_folder_id",
        readonly=False,
        string="Recruitment Documents Folder",
    )
    recruitment_tag_ids = of.Many2many(
        related="company_id.recruitment_tag_ids",
        readonly=False,
        string="Recruitment Documents Tags",
    )
