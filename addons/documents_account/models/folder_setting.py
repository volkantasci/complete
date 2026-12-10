# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as of
from odoo import models

_DOC_MODEL = "documents.document"


class HubAccountFolderSetting(models.Model):
    _name = "documents.account.folder.setting"
    _description = "Accounting Journal Documents Sync Mapping"
    _order = "journal_id, id"

    company_id = of.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        ondelete="cascade",
        index=True,
    )
    company_account_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        related="company_id.account_folder_id",
        string="Company Accounting Root",
    )
    journal_id = of.Many2one(
        comodel_name="account.journal",
        string="Journal",
        required=True,
        ondelete="cascade",
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Folder",
        required=True,
        index=True,
        domain=(
            "[('type', '=', 'folder'), ('shortcut_document_id', '=', False), "
            "('id', 'child_of', company_account_folder_id), "
            "('company_id', 'in', (company_id, False))]"
        ),
    )
    tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="documents_account_folder_setting_tag_rel",
        column1="setting_id",
        column2="tag_id",
        string="Tags",
    )

    _journal_unique = models.Constraint(
        "UNIQUE(journal_id)",
        "Each accounting journal can only have one Documents synchronization rule.",
    )
