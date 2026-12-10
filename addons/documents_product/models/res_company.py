# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


class HubProductCompany(models.Model):
    _inherit = "res.company"

    documents_product_settings = of.Boolean(
        string="Centralize Product Files",
        default=False,
    )
    product_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Products Workspace",
        check_company=True,
        compute="_compute_product_folder_id",
        store=True,
        readonly=False,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
        default=lambda self: self.env.ref(
            "documents.document_products_folder", raise_if_not_found=False
        ),
    )
    product_tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="product_tags_table",
        column1="company_id",
        column2="tag_id",
        string="Product Tags",
    )

    @api.depends("documents_product_settings")
    def _compute_product_folder_id(self) -> None:
        seeded = self.env.ref("documents_product.document_product_folder", raise_if_not_found=False)
        if not seeded:
            seeded = self.env.ref("documents.document_products_folder", raise_if_not_found=False)
        self._reset_default_documents_folder_id(
            "documents_product_settings", "product_folder_id", seeded
        )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return [
            "|",
            "&",
            ("documents_product_settings", "=", True),
            ("product_folder_id", "in", list(folder_ids)),
        ] + list(base_dom)


class HubProductConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_product_settings = of.Boolean(
        related="company_id.documents_product_settings",
        readonly=False,
        string="Product",
    )
    product_folder_id = of.Many2one(
        related="company_id.product_folder_id",
        readonly=False,
        string="Product Documents Folder",
    )
    product_tag_ids = of.Many2many(
        related="company_id.product_tag_ids",
        readonly=False,
        string="Product Documents Tags",
    )
