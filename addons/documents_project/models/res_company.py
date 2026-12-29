# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of
from odoo.exceptions import ValidationError

_DOC_MODEL = "documents.document"


class HubProjectCompany(models.Model):
    _inherit = "res.company"

    documents_project_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Default Project Folder",
        domain=(
            "[('type', '=', 'folder'), ('shortcut_document_id', '=', False), "
            "('company_id', 'in', (id, False))]"
        ),
        default=lambda self: self.env.ref(
            "documents_project.document_project_folder", raise_if_not_found=False
        ),
    )

    @api.constrains("documents_project_folder_id")
    def _check_documents_project_folder_company(self) -> None:
        for company in self:
            folder = company.documents_project_folder_id
            if folder and folder.company_id and folder.company_id != company:
                raise ValidationError(
                    self.env._(
                        "Default project folder '%(folder)s' belongs to '%(owner)s' and cannot be "
                        "assigned to '%(target)s'.",
                        folder=folder.name,
                        owner=folder.company_id.name,
                        target=company.name,
                    )
                )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return ["|", ("documents_project_folder_id", "in", list(folder_ids))] + list(base_dom)


class HubProjectConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_project_folder_id = of.Many2one(
        related="company_id.documents_project_folder_id",
        readonly=False,
        string="Default Project Folder",
    )
    documents_project_disable_folder_creation = of.Boolean(
        string="Disable Project Folder Creation",
        config_parameter="documents_project.disable_folder_creation",
        help="When set, creating projects does not create their documents folders.",
    )
