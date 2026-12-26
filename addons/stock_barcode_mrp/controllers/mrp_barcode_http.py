# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import io
from typing import Any

from odoo import Command, http
from odoo.addons.stock_barcode.controllers.main import StockBarcodeController
from odoo.http import request
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from werkzeug.exceptions import NotFound

_MRP_SHEET_TYPE = "barcode_mrp_commands_and_operation_types"
_MRP_DEMO_SHEET_TYPE = "mrp_demo_sheet"
_MRP_COMMAND_ENTRIES: list[tuple[str, str]] = [
    ("OCDMENU", "Main Menu"),
    ("OCDDISC", "Discard"),
    ("OBTVALI", "Produce"),
    ("OCDCANC", "Cancel"),
    ("OBTPRMO", "Print Production Order"),
    ("OBTPRPL", "Print Finished Product Label"),
    ("OBTSCRA", "Scrap"),
]


def _normalize_inline_commands(field_val: Any) -> Any:
    """Convert raw inline dictionary payloads (e.g. lot_producing_ids) to ORM Command ops."""
    if isinstance(field_val, list) and field_val and all(isinstance(it, dict) for it in field_val):
        return [Command.create(dict(item)) for item in field_val]
    return field_val


class MrpBarcodeHttpController(StockBarcodeController):
    def _cb_main_menu_groups(self, user: Any) -> dict[str, bool]:
        flags = super()._cb_main_menu_groups(user)
        flags["group_mrp_byproducts"] = user.has_group("mrp.group_mrp_byproducts")
        return flags

    def _try_open_production(self, code: str, companies: list[int]) -> dict[str, Any] | None:
        order = request.env["mrp.production"].search(
            [("name", "=", code), ("company_id", "in", companies)], limit=1
        )
        if not order:
            return None
        return {"action": order.action_open_barcode_client_action()}

    def _try_create_production(self, code: str, companies: list[int]) -> dict[str, Any] | None:
        op_type = request.env["stock.picking.type"].search(
            [
                ("active", "=", True),
                ("code", "=", "mrp_operation"),
                ("barcode", "=", code),
                ("company_id", "in", [False, *companies]),
            ],
            limit=1,
        )
        if not op_type:
            return None
        target_company = op_type.company_id.id or request.env.company.id
        return {
            "action": request.env["mrp.production"]._get_new_production_client_action(
                picking_type_id=op_type.id,
                company_id=target_company,
            )
        }

    def _scan_main_menu_record(
        self, code: str, parsed_code: str, companies: list[int]
    ) -> dict[str, Any] | None:
        existing = self._try_open_production(code, companies)
        if existing is not None:
            return existing
        created = self._try_create_production(code, companies)
        if created is not None:
            return created
        return super()._scan_main_menu_record(code, parsed_code, companies)

    def _dispatch_get_barcode_data(
        self, model: str, res_id: Any = False, context: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        if model == "mrp.production":
            mo_env = request.env["mrp.production"]
            if context:
                allowed = {
                    k: v
                    for k, v in context.items()
                    if k in ("default_picking_type_id", "default_company_id")
                }
                if allowed:
                    mo_env = mo_env.with_context(**allowed)
            record = mo_env.browse(int(res_id)) if res_id else mo_env.browse()
            return record._get_stock_barcode_data()
        return super()._dispatch_get_barcode_data(model, res_id=res_id, context=context)

    def _dispatch_save_barcode_data(
        self,
        model: str,
        res_id: Any = False,
        write_field: str | None = None,
        write_vals: Any = None,
        tz: Any = None,
    ) -> dict[str, Any] | None:
        if model == "mrp.production" and res_id:
            order = request.env["mrp.production"].browse(int(res_id))
            if isinstance(write_vals, dict):
                return order.cb_save_mo_line(write_vals)
            if isinstance(write_vals, list):
                for entry in write_vals:
                    if isinstance(entry, dict):
                        order.cb_save_mo_line(entry)
            return order._get_stock_barcode_data()
        return super()._dispatch_save_barcode_data(
            model, res_id=res_id, write_field=write_field, write_vals=write_vals, tz=tz
        )

    @http.route("/stock_barcode_mrp/save_barcode_data", type="jsonrpc", auth="user")
    def save_mrp_barcode_data(self, model_vals: list[Any] | None = None) -> dict[str, Any]:
        """Persist batched manufacturing-order and move-line mutations atomically."""
        self._require_barcode_user()
        env = request.env
        active_order = env["mrp.production"].browse()
        pending_lines: list[tuple[int, dict[str, Any], bool]] = []

        for item in model_vals or []:
            target_model, rec_id, raw_vals = item[0], item[1], dict(item[2] or {})
            is_new_byproduct = bool(raw_vals.pop("newByProduct", False))
            if target_model == "mrp.production":
                if "lot_producing_ids" in raw_vals:
                    raw_vals["lot_producing_ids"] = _normalize_inline_commands(
                        raw_vals["lot_producing_ids"]
                    )
                if not rec_id:
                    active_order = env["mrp.production"]._cb_create_and_confirm(raw_vals)
                else:
                    active_order = env["mrp.production"].browse(int(rec_id))
                    active_order.with_context(barcode_view=True).write(raw_vals)
                    if active_order.state == "draft" and active_order.product_id:
                        active_order.action_confirm()
            elif target_model == "stock.move.line":
                pending_lines.append((int(rec_id or 0), raw_vals, is_new_byproduct))

        ml_model = env["stock.move.line"]
        for line_pk, line_vals, is_byproduct in pending_lines:
            ctx_ml = ml_model.with_context(
                barcode_view=True,
                newByProduct=is_byproduct,
                mark_picked=bool(line_vals.get("picked", line_vals.get("quantity", 0))),
            )
            if line_pk:
                existing_ml = ctx_ml.browse(line_pk)
                existing_ml.write(line_vals)
                if not active_order:
                    active_order = (
                        existing_ml.move_id.raw_material_production_id
                        or existing_ml.move_id.production_id
                        or existing_ml.production_id
                    )
            else:
                if active_order:
                    if is_byproduct:
                        line_vals.setdefault("production_id", active_order.id)
                    elif not line_vals.get("production_id"):
                        line_vals.setdefault("raw_material_production_id", active_order.id)
                created_ml = ctx_ml.create(line_vals)
                if not active_order:
                    active_order = (
                        created_ml.move_id.raw_material_production_id
                        or created_ml.move_id.production_id
                        or created_ml.production_id
                    )

        if active_order and active_order.exists():
            return active_order._get_stock_barcode_data()
        return env["mrp.production"].browse()._get_stock_barcode_data()

    def _cb_serialize_lookup_product(self, prod: Any) -> dict[str, Any]:
        info = super()._cb_serialize_lookup_product(prod)
        info["is_kits"] = bool(prod.is_kits)
        lot_seq = getattr(prod, "lot_sequence_id", False)
        info["lot_sequence_id"] = lot_seq.id if lot_seq else False
        return info

    def _render_barcode_sheet_pdf(self, barcode_type: str) -> bytes:
        if barcode_type in (_MRP_SHEET_TYPE, _MRP_DEMO_SHEET_TYPE):
            if not request.env.user.has_group("mrp.group_mrp_user"):
                raise NotFound()
            buffer = io.BytesIO()
            doc = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
            width, height = A4
            self._draw_barcode_grid_page(
                doc, width, height, "Manufacturing Barcode Commands", _MRP_COMMAND_ENTRIES
            )
            op_types = request.env["stock.picking.type"].search(
                [
                    ("active", "=", True),
                    ("code", "=", "mrp_operation"),
                    ("barcode", "!=", False),
                    ("company_id", "in", request.env.companies.ids),
                ]
            )
            if op_types:
                type_cards = [
                    (
                        pt.barcode,
                        f"{pt.warehouse_id.code or ''}: {pt.name}".strip(": "),
                    )
                    for pt in op_types
                ]
                self._draw_barcode_grid_page(
                    doc, width, height, "Manufacturing Operation Types", type_cards
                )
            if barcode_type == _MRP_DEMO_SHEET_TYPE:
                sample_items = request.env["product.product"].search(
                    [("barcode", "!=", False), ("bom_ids", "!=", False)], limit=16
                )
                if sample_items:
                    self._draw_barcode_grid_page(
                        doc,
                        width,
                        height,
                        "Manufacturing Sample Products",
                        [(item.barcode, item.display_name) for item in sample_items],
                    )
            doc.save()
            return buffer.getvalue()
        return super()._render_barcode_sheet_pdf(barcode_type)
