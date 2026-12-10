# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


def _effective_product_company(record):
    return record.company_id or record.env.company


class HubProductTemplate(models.Model):
    _name = "product.template"
    _inherit = ["product.template", "documents.mixin"]

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = _effective_product_company(self)
        return bool(company.documents_product_settings and company.product_folder_id)

    def _get_document_folder(self) -> object:
        return _effective_product_company(self).product_folder_id

    def _get_document_tags(self):
        return _effective_product_company(self).product_tag_ids

    def _get_document_vals_access_rights(self) -> dict:
        return {}


class HubProductProduct(models.Model):
    _name = "product.product"
    _inherit = ["product.product", "documents.mixin"]

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = _effective_product_company(self)
        return bool(company.documents_product_settings and company.product_folder_id)

    def _get_document_folder(self) -> object:
        return _effective_product_company(self).product_folder_id

    def _get_document_tags(self):
        return _effective_product_company(self).product_tag_ids

    def _get_document_vals_access_rights(self) -> dict:
        return {}
