# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class FieldServiceStockSettings(models.TransientModel):
    _inherit = "res.config.settings"

    @api.onchange("group_stock_production_lot")
    def _onchange_group_stock_production_lot(self):
        self.group_field_service_allow_equipment = (
            self.group_field_service_allow_equipment and self.group_stock_production_lot
        )

    @api.onchange("group_field_service_allow_equipment")
    def _onchange_group_field_service_allow_equipment(  # enable lots/serials
        self,
    ):
        self.group_stock_production_lot = (
            self.group_stock_production_lot or self.group_field_service_allow_equipment
        )
