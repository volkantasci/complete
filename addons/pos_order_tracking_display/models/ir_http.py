# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrHttp(models.AbstractModel):  # pos-otd
    _inherit = 'ir.http'

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        listed = super()._get_translation_frontend_modules_name()
        return [*listed, 'pos_order_tracking_display']

