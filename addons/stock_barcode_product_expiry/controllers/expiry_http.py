# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import fields
from odoo.addons.stock_barcode.controllers.main import StockBarcodeController


class ExpiryBarcodeHttpController(StockBarcodeController):
    def _cb_serialize_lookup_product(self, prod: Any) -> dict[str, Any]:
        info = super()._cb_serialize_lookup_product(prod)
        info["use_expiration_date"] = bool(prod.use_expiration_date)
        info["use_time"] = int(prod.use_time or 0)
        info["expiration_time"] = int(prod.expiration_time or 0)
        return info

    def _cb_serialize_lookup_lot(self, lot: Any) -> dict[str, Any]:
        info = super()._cb_serialize_lookup_lot(lot)
        info["expiration_date"] = (
            fields.Datetime.to_string(lot.expiration_date) if lot.expiration_date else False
        )
        info["is_expired"] = bool(lot.product_expiry_alert)
        return info
