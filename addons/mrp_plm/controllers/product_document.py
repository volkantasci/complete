# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.product.controllers.product_document import ProductDocumentController


class ProductDocumentControllerECO(ProductDocumentController):
    def is_model_valid(self, res_model):
        if res_model == "mrp.eco":
            return True
        return super().is_model_valid(res_model)
