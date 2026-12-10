# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo.addons.mrp_workorder.controllers.main import ShopFloorController
from odoo.exceptions import UserError
from odoo.http import request

_EXTRA_BARCODES = ("PASS", "FAIL")
_MODEL_CHECK = "quality.check"


class QualityShopFloorController(ShopFloorController):
    def _supported_barcode_commands(self) -> tuple[str, ...]:
        return (*super()._supported_barcode_commands(), *_EXTRA_BARCODES)

    def _dispatch_extra_action(self, action_name: str, data: dict[str, Any]) -> dict[str, Any]:
        env = request.env
        check_id = int(data.get("check_id") or 0)
        if action_name == "step_fail":
            chk = env[_MODEL_CHECK].browse(check_id).exists()
            if not chk:
                raise UserError(env._("Quality check record not found."))
            outcome = chk.action_fail_and_next()
            return {"ok": True, "action": outcome if isinstance(outcome, dict) else False}

        if action_name == "step_pass":
            chk = env[_MODEL_CHECK].browse(check_id).exists()
            if not chk:
                raise UserError(env._("Quality check record not found."))
            outcome = chk.action_pass_and_next()
            return {"ok": True, "action": outcome if isinstance(outcome, dict) else False}

        if action_name == "step_measure":
            chk = env[_MODEL_CHECK].browse(check_id).exists()
            if not chk:
                raise UserError(env._("Quality check record not found."))
            raw_val = data.get("measure", 0.0)
            try:
                numeric = float(raw_val)
            except (TypeError, ValueError) as exc:
                raise UserError(env._("Provide a valid numeric measurement.")) from exc
            chk.write({"measure": numeric})
            outcome = chk.do_measure()
            return {
                "ok": True,
                "quality_state": chk.quality_state,
                "result": chk.result or "",
                "action": outcome if isinstance(outcome, dict) else False,
            }

        return super()._dispatch_extra_action(action_name, data)
