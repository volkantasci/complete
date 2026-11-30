# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class QualityCheckLabelLayout(models.TransientModel):
    _name = "quality.check.label.layout"
    _inherit = "product.label.layout"
    _description = "Shop Floor Step Product Label Layout"
