# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"

_RECEPTION_MODE_CHOICES = [
    ("journal", "Receive as Bills"),
    ("documents", "Receive as Documents"),
]


class HubPeppolCompany(models.Model):
    _inherit = "res.company"

    peppol_reception_mode = of.Selection(
        selection=_RECEPTION_MODE_CHOICES,
        string="Peppol Reception Mode",
        default="journal",
        required=True,
    )
    documents_account_peppol_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Document Folder",
        check_company=True,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
        default=lambda self: self.env.ref(
            "documents.document_finance_folder", raise_if_not_found=False
        ),
    )
    documents_account_peppol_tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="company_peppol_document_tag_rel",
        column1="company_id",
        column2="tag_id",
        string="Document Tags",
    )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return [
            "|",
            "&",
            ("peppol_reception_mode", "=", "documents"),
            ("documents_account_peppol_folder_id", "in", list(folder_ids)),
        ] + list(base_dom)


class HubPeppolConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    peppol_reception_mode = of.Selection(
        related="company_id.peppol_reception_mode",
        readonly=False,
        string="Peppol Reception Mode",
    )
    documents_account_peppol_folder_id = of.Many2one(
        related="company_id.documents_account_peppol_folder_id",
        readonly=False,
        string="Document Folder",
    )
    documents_account_peppol_tag_ids = of.Many2many(
        related="company_id.documents_account_peppol_tag_ids",
        readonly=False,
        string="Document Tags",
    )

    @api.depends("peppol_reception_mode", "account_peppol_proxy_state")
    def _compute_peppol_purchase_journal_required(self) -> None:
        super()._compute_peppol_purchase_journal_required()
        for cfg in self:
            if (
                cfg.peppol_reception_mode == "documents"
                and cfg.company_id
                and cfg.company_id._peppol_allows_document_reception()
            ):
                cfg.peppol_purchase_journal_required = False

    @api.onchange("peppol_reception_mode")
    def _onchange_peppol_reception_mode(self) -> None:
        finance = self.env.ref("documents.document_finance_folder", raise_if_not_found=False)
        for cfg in self:
            if (
                cfg.peppol_reception_mode == "documents"
                and not cfg.documents_account_peppol_folder_id
            ):
                cfg.documents_account_peppol_folder_id = finance
            cfg._compute_peppol_purchase_journal_required()
