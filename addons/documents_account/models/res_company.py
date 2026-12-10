# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


class HubAccountCompany(models.Model):
    _inherit = "res.company"

    account_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Accounting Folder",
        check_company=True,
        compute="_compute_account_folder_id",
        store=True,
        readonly=False,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
    )

    @api.depends()
    def _compute_account_folder_id(self) -> None:
        default_root = self.env.ref("documents.document_finance_folder", raise_if_not_found=False)
        for company in self:
            if not company.account_folder_id and default_root and default_root.active:
                company.account_folder_id = default_root

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        parent_domain = super()._get_used_folder_ids_domain(folder_ids)
        return ["|", ("account_folder_id", "in", list(folder_ids))] + list(parent_domain)


class HubAccountConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    account_folder_id = of.Many2one(
        related="company_id.account_folder_id",
        readonly=False,
        string="Folder",
    )
