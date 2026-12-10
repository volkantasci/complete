# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import models

_MODEL_CHECK = "quality.check"
_MODEL_WIZ = "quality.check.wizard"
_CLOSE_ACTION = {"type": "ir.actions.act_window_close"}


class QualityWoWorksheetCheck(models.Model):
    _inherit = _MODEL_CHECK

    def action_fill_sheet(self) -> dict[str, Any]:
        self.ensure_one()
        return self.action_quality_worksheet()

    def action_worksheet_check(self) -> dict[str, Any] | bool:
        self.ensure_one()
        target = self
        if not self.env.context.get("quality_wizard_id") and _MODEL_WIZ in self.env:
            backing = self.env[_MODEL_WIZ].create(
                {
                    "check_ids": [(6, 0, [self.id])],
                    "current_check_id": self.id,
                    "position_current_check": 1,
                }
            )
            target = self.with_context(
                quality_wizard_id=backing.id,
                default_check_ids=[self.id],
                default_current_check_id=self.id,
                position_current_check=1,
                nb_checks=1,
                is_last_check=True,
            )
        parent_res = super(QualityWoWorksheetCheck, target).action_worksheet_check()
        if self.workorder_id and not self.env.context.get("from_worksheet"):
            self._stamp_active_operator()
            next_res = self._next()
            if isinstance(next_res, dict):
                return next_res
            return dict(_CLOSE_ACTION)
        return parent_res
