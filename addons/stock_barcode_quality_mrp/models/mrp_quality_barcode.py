# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import models

_QUALITY_MGR_XMLID = "quality.group_quality_manager"


class ProductionQualityBarcodeBridge(models.Model):
    _inherit = "mrp.production"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        if "quality_check_todo" not in cols:
            cols.append("quality_check_todo")
        return cols

    def _cb_serialize_mo(self) -> dict[str, Any]:
        header = super()._cb_serialize_mo()
        header["quality_check_fail"] = bool(self.quality_check_fail) if self else False
        header["quality_check_todo"] = bool(self.quality_check_todo) if self else False
        return header

    def cb_validate_production(self) -> dict[str, Any]:
        """Route non-managers to pending order-level MO inspections before marking done."""
        self.ensure_one()
        if (
            self.state not in ("done", "cancel")
            and self.quality_check_todo
            and not self.env.user.has_group(_QUALITY_MGR_XMLID)
        ):
            wizard_action = self.with_context(barcode_view=True).check_quality()
            if isinstance(wizard_action, dict):
                return {
                    "action": wizard_action,
                    "data": self._get_stock_barcode_data(),
                    "status": "action",
                }
        return super().cb_validate_production()
