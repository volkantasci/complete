# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import api, models
from odoo import fields as of

_CLOSED_STATES = frozenset({"draft", "cancel", "done"})
_PRESERVE_FLAG = "keep_subcontract_production"


def _resolve_or_create_lot(line: Any, raw_label: str) -> Any:
    cleaned = raw_label.strip()
    lot_env = line.env["stock.lot"]
    owner_company = line.company_id or line.picking_id.company_id or line.env.company
    found = lot_env.search(
        [
            ("name", "=", cleaned),
            ("product_id", "=", line.product_id.id),
            ("company_id", "in", [False, owner_company.id]),
        ],
        limit=1,
    )
    if found:
        return found
    return lot_env.create(
        {
            "company_id": owner_company.id,
            "name": cleaned,
            "product_id": line.product_id.id,
        }
    )


class SubcontractMoveBarcode(models.Model):
    _inherit = "stock.move"

    def split_uncompleted_moves(self) -> Any:
        """Keep linked subcontracting orders alive while splitting partial receipts."""
        sub_moves = self.filtered("is_subcontract")
        if not sub_moves:
            return super().split_uncompleted_moves()
        preserved_self = self.with_context(**{_PRESERVE_FLAG: True})
        new_siblings = super(SubcontractMoveBarcode, preserved_self).split_uncompleted_moves()
        alive_parents = sub_moves.exists()
        claimed_origs = alive_parents.mapped("move_orig_ids")
        for sibling in new_siblings.filtered("is_subcontract").exists():
            shared = sibling.move_orig_ids & claimed_origs
            if shared:
                sibling.write({"move_orig_ids": [(3, orig.id) for orig in shared]})
                if sibling.picking_id and hasattr(sibling.picking_id, "_subcontracted_produce"):
                    bom = sibling._get_subcontract_bom()
                    if bom:
                        sibling.picking_id._subcontracted_produce([(sibling, bom)])
        if alive_parents and hasattr(alive_parents, "_sync_subcontracting_productions"):
            alive_parents.with_context(**{_PRESERVE_FLAG: True})._sync_subcontracting_productions()
        return new_siblings

    def _clean_merged(self) -> Any:
        """Detach upstream production pointers on merged subcontract moves to avoid cancellation."""
        if self.env.context.get(_PRESERVE_FLAG):
            linked_sub = self.filtered("is_subcontract")
            if linked_sub:
                linked_sub.write({"move_orig_ids": [(5, 0, 0)]})
        return super()._clean_merged()


class SubcontractMoveLineBarcode(models.Model):
    _inherit = "stock.move.line"

    is_subcontract_stock_barcode = of.Boolean(
        compute="_compute_subcontract_barcode_flag",
        string="Subcontract Barcode Eligible",
    )

    @api.depends("move_id.is_subcontract", "state")
    def _compute_subcontract_barcode_flag(self) -> None:
        for row in self:
            is_open = row.state not in _CLOSED_STATES
            row.is_subcontract_stock_barcode = bool(is_open and row.move_id.is_subcontract)

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        for extra in ("is_subcontract_stock_barcode", "state"):
            if extra not in cols:
                cols.append(extra)
        return cols

    @api.depends("move_id.is_subcontract")
    def _compute_cb_lot_input_mode(self) -> None:
        super()._compute_cb_lot_input_mode()
        for row in self:
            if row.move_id.is_subcontract and row.tracking in ("lot", "serial"):
                row.hide_lot = False
                row.hide_lot_name = True

    @api.model_create_multi
    def create(self, vals_list: list[dict[str, Any]]) -> Any:
        move_env = self.env["stock.move"]
        adjusted: list[dict[str, Any]] = []
        for entry in vals_list:
            copy_entry = dict(entry)
            move_pk = copy_entry.get("move_id")
            if move_pk:
                parent_move = move_env.browse(move_pk)
                if parent_move.is_subcontract and parent_move.location_id:
                    copy_entry["location_id"] = parent_move.location_id.id
            adjusted.append(copy_entry)
        records = super().create(adjusted)
        for row, entry in zip(records, adjusted, strict=True):
            raw_lot = entry.get("lot_name")
            if row.move_id.is_subcontract and raw_lot and not row.lot_id and row.product_id:
                persisted = _resolve_or_create_lot(row, str(raw_lot))
                super(SubcontractMoveLineBarcode, row).write(
                    {"lot_id": persisted.id, "lot_name": False}
                )
        return records

    def write(self, vals: dict[str, Any]) -> bool:
        raw_lot = vals.get("lot_name")
        if raw_lot and not vals.get("lot_id"):
            sub_rows = self.filtered(lambda r: r.move_id.is_subcontract and r.product_id)
            other_rows = self - sub_rows
            ok = True
            if other_rows:
                ok = super(SubcontractMoveLineBarcode, other_rows).write(vals)
            for row in sub_rows:
                persisted = _resolve_or_create_lot(row, str(raw_lot))
                per_row_vals = dict(vals)
                per_row_vals["lot_id"] = persisted.id
                per_row_vals["lot_name"] = False
                ok = super(SubcontractMoveLineBarcode, row).write(per_row_vals) and ok
            return ok
        return super().write(vals)


class SubcontractPickingBarcode(models.Model):
    _inherit = "stock.picking"

    def _subcontracted_produce(self, subcontract_details: list[tuple[Any, Any]]) -> Any:
        if self.env.context.get(_PRESERVE_FLAG):
            pending_pairs = [
                (mv, bom)
                for mv, bom in subcontract_details
                if not mv.move_orig_ids.production_id
            ]
            if not pending_pairs:
                return None
            return super()._subcontracted_produce(pending_pairs)
        return super()._subcontracted_produce(subcontract_details)

    def _cb_serialize_move_line(self, ml: Any, demand: float) -> dict[str, Any]:
        payload = super()._cb_serialize_move_line(ml, demand)
        payload.update(
            {
                "hide_lot": bool(ml.hide_lot),
                "hide_lot_name": bool(ml.hide_lot_name),
                "is_subcontract_stock_barcode": bool(ml.is_subcontract_stock_barcode),
                "state": ml.state,
            }
        )
        return payload

    def _cb_serialize_unreserved_move(self, move: Any) -> dict[str, Any]:
        payload = super()._cb_serialize_unreserved_move(move)
        is_sub_open = bool(move.is_subcontract and move.state not in _CLOSED_STATES)
        payload["is_subcontract_stock_barcode"] = is_sub_open
        if is_sub_open and move.product_id.tracking in ("lot", "serial"):
            payload["hide_lot"] = False
            payload["hide_lot_name"] = True
        return payload
