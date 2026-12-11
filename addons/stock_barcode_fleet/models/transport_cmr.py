# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, models

_CMR_SINGLE_XMLID = "stock_fleet.action_report_cmr"
_CMR_BATCH_XMLID = "stock_fleet.action_report_cmr_batch"
_OUTGOING_CODE = "outgoing"


def _build_cmr_report_action(recordset: Any, report_xmlid: str) -> dict[str, Any]:
    report_rec = recordset.env.ref(report_xmlid)
    action_dict = report_rec.with_context(discard_logo_check=True).report_action(
        recordset, config=False
    )
    action_dict["close_on_report_download"] = True
    return action_dict


def _make_cmr_descriptor(
    entry_key: str,
    rpc_method: str,
    marker_class: str,
    title: str,
) -> dict[str, Any]:
    return {
        "builtin": False,
        "css_class": marker_class,
        "key": entry_key,
        "label": title,
        "method": rpc_method,
    }


class TransferCmrBarcodeBridge(models.Model):
    _inherit = "stock.picking"

    def action_print_cmr(self) -> dict[str, Any]:
        """Build the Fleet single-transfer CMR PDF action without config popups."""
        return _build_cmr_report_action(self, _CMR_SINGLE_XMLID)

    def _cb_get_print_actions(self) -> list[dict[str, Any]]:
        entries = list(super()._cb_get_print_actions())
        if self.picking_type_id.code == _OUTGOING_CODE:
            entries.append(
                _make_cmr_descriptor("cmr", "action_print_cmr", "o_print_cmr", _("Print CMR"))
            )
        return entries


class BatchTransferCmrBarcodeBridge(models.Model):
    _inherit = "stock.picking.batch"

    def action_print_cmr_batch(self) -> dict[str, Any]:
        """Build the consolidated Fleet batch CMR PDF action without config popups."""
        return _build_cmr_report_action(self, _CMR_BATCH_XMLID)

    def _cb_get_batch_print_actions(self) -> list[dict[str, Any]]:
        entries = list(super()._cb_get_batch_print_actions())
        op_type = self.picking_type_id or self.picking_ids[:1].picking_type_id
        if op_type and op_type.code == _OUTGOING_CODE:
            entries.append(
                _make_cmr_descriptor(
                    "cmr_batch",
                    "action_print_cmr_batch",
                    "o_print_cmr_batch",
                    _("Print CMR"),
                )
            )
        return entries
