# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, models
from odoo import fields as of

_MRP_CODE = "mrp_operation"


class ProductMrpBarcodeFields(models.Model):
    _inherit = "product.product"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        for name in ("is_kits", "lot_sequence_id"):
            if name not in cols:
                cols.append(name)
        return cols


class MoveMrpBarcodeBridge(models.Model):
    _inherit = "stock.move"

    is_kit_component = of.Boolean(
        compute="_compute_is_kit_component",
        string="Phantom Kit Component",
    )

    @api.depends("bom_line_id.bom_id.type")
    def _compute_is_kit_component(self) -> None:
        for mv in self:
            mv.is_kit_component = bool(mv.bom_line_id and mv.bom_line_id.bom_id.type == "phantom")

    @api.model_create_multi
    def create(self, vals_list: list[dict[str, Any]]) -> Any:
        bom_line_env = self.env["mrp.bom.line"]
        prepared: list[dict[str, Any]] = []
        for entry in vals_list:
            row = dict(entry)
            if row.get("bom_line_id") and not row.get("uom_id"):
                bline = bom_line_env.browse(row["bom_line_id"])
                if bline.product_uom_id:
                    row["uom_id"] = bline.product_uom_id.id
            prepared.append(row)
        return super().create(prepared)

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        for name in ("uom_id", "bom_line_id", "is_kit_component"):
            if name not in cols:
                cols.append(name)
        return cols

    def _should_bypass_set_qty_producing(self) -> bool:
        if self.env.context.get("barcode_view") and self.raw_material_production_id:
            op_type = self.raw_material_production_id.picking_type_id
            if op_type.restrict_scan_product:
                return True
            if (
                self.has_tracking in ("lot", "serial")
                and op_type.restrict_scan_tracking_number == "mandatory"
            ):
                return True
        return super()._should_bypass_set_qty_producing()

    def split_uncompleted_moves(self) -> Any:
        mrp_moves = self.filtered(
            lambda m: m.raw_material_production_id
            or (m.production_id and m.production_id.product_id != m.product_id)
        )
        other_moves = self - mrp_moves
        created = (
            super(MoveMrpBarcodeBridge, other_moves).split_uncompleted_moves()
            if other_moves
            else self.env["stock.move"]
        )
        ml_env = self.env["stock.move.line"]
        for mv in mrp_moves:
            if mv.state in ("done", "cancel", "draft") or mv.product_uom_qty <= 0.0:
                continue
            picked_rows = mv.move_line_ids.filtered(lambda r: r.picked and r.quantity > 0.0)
            unpicked_rows = mv.move_line_ids - picked_rows
            done_qty = sum(r.uom_id._compute_quantity(r.quantity, mv.uom_id) for r in picked_rows)
            remainder = mv.product_uom_qty - done_qty
            if picked_rows and mv.uom_id.compare(remainder, 0.0) > 0 and not unpicked_rows:
                ml_vals: dict[str, Any] = {
                    "company_id": mv.company_id.id,
                    "location_dest_id": mv.location_dest_id.id,
                    "location_id": mv.location_id.id,
                    "move_id": mv.id,
                    "picked": False,
                    "product_id": mv.product_id.id,
                    "quantity": remainder,
                    "uom_id": mv.uom_id.id,
                }
                if mv.raw_material_production_id:
                    ml_vals["production_id"] = mv.raw_material_production_id.id
                elif mv.production_id:
                    ml_vals["production_id"] = mv.production_id.id
                ml_env.create(ml_vals)
        return created


class MoveLineMrpBarcodeBridge(models.Model):
    _inherit = "stock.move.line"

    cb_raw_production_id = of.Many2one(
        related="move_id.raw_material_production_id",
        readonly=True,
    )
    pick_type_create_components_lots = of.Boolean(
        related="move_id.raw_material_production_id.picking_type_id.use_create_components_lots",
        readonly=True,
    )

    @api.depends("move_id.raw_material_production_id", "move_id.production_id", "production_id")
    def _compute_cb_parent_locations(self) -> None:
        super()._compute_cb_parent_locations()
        for row in self:
            raw_mo = row.move_id.raw_material_production_id
            fin_mo = row.move_id.production_id or row.production_id
            if raw_mo:
                row.parent_location_id = raw_mo.location_src_id
                row.parent_location_dest_id = raw_mo.production_location_id
            elif fin_mo:
                row.parent_location_id = fin_mo.production_location_id
                row.parent_location_dest_id = fin_mo.location_dest_id

    @api.depends(
        "move_id.raw_material_production_id.picking_type_id.use_create_components_lots",
        "move_id.production_id",
        "production_id",
    )
    def _compute_cb_lot_input_mode(self) -> None:
        super()._compute_cb_lot_input_mode()
        for row in self:
            tracked = row.tracking in ("lot", "serial")
            raw_mo = row.move_id.raw_material_production_id
            fin_mo = row.move_id.production_id or row.production_id
            if raw_mo:
                allow_create = raw_mo.picking_type_id.use_create_components_lots
                row.hide_lot_name = not (tracked and allow_create)
                row.hide_lot = not tracked
            elif fin_mo:
                row.hide_lot_name = not tracked
                row.hide_lot = not tracked

    @api.depends("quantity", "picked")
    def _compute_cb_qty_done(self) -> None:
        super()._compute_cb_qty_done()
        if self.env.context.get("barcode_view"):
            for row in self:
                if (
                    row.move_id.raw_material_production_id
                    and not row.picked
                    and row.move_id._should_bypass_set_qty_producing()
                ):
                    row.qty_done = 0.0

    def _inverse_cb_qty_done(self) -> None:
        if "mark_picked" in self.env.context:
            mark_flag = bool(self.env.context["mark_picked"])
            for row in self:
                row.quantity = row.qty_done
                row.picked = mark_flag
            return
        super()._inverse_cb_qty_done()

    @api.model_create_multi
    def create(self, vals_list: list[dict[str, Any]]) -> Any:
        mo_env = self.env["mrp.production"]
        move_env = self.env["stock.move"]
        is_byproduct_ctx = bool(self.env.context.get("newByProduct"))
        prepared: list[dict[str, Any]] = []
        for entry in vals_list:
            row = dict(entry)
            raw_mo_id = row.pop("raw_material_production_id", None)
            if not row.get("move_id") and row.get("product_id"):
                fin_mo_id = row.get("production_id")
                target_mo = (
                    mo_env.browse(raw_mo_id or fin_mo_id)
                    if (raw_mo_id or fin_mo_id)
                    else mo_env.browse()
                )
                if target_mo:
                    prod = self.env["product.product"].browse(int(row["product_id"]))
                    as_byp = bool(
                        is_byproduct_ctx
                        or (fin_mo_id and not raw_mo_id and prod != target_mo.product_id)
                    )
                    pool = target_mo.move_byproduct_ids if as_byp else target_mo.move_raw_ids
                    found_move = pool.filtered(
                        lambda m, p=prod: m.product_id == p and m.state not in ("done", "cancel")
                    )[:1]
                    if not found_move:
                        mv_vals: dict[str, Any] = {
                            "additional": True,
                            "company_id": target_mo.company_id.id,
                            "location_dest_id": (
                                row.get("location_dest_id") or target_mo.location_dest_id.id
                                if as_byp
                                else target_mo.production_location_id.id
                            ),
                            "location_id": (
                                target_mo.production_location_id.id
                                if as_byp
                                else row.get("location_id") or target_mo.location_src_id.id
                            ),
                            "product_id": prod.id,
                            "product_uom_qty": 0.0,
                            "uom_id": row.get("uom_id") or prod.uom_id.id,
                        }
                        if as_byp:
                            mv_vals["production_id"] = target_mo.id
                        else:
                            mv_vals["raw_material_production_id"] = target_mo.id
                        found_move = move_env.create(mv_vals)
                        found_move._action_confirm()
                    row["move_id"] = found_move.id
                    row.setdefault("production_id", target_mo.id)
                    row.setdefault("company_id", target_mo.company_id.id)
                    row.setdefault("location_id", found_move.location_id.id)
                    row.setdefault("location_dest_id", found_move.location_dest_id.id)
                    row.setdefault("uom_id", found_move.uom_id.id)
            prepared.append(row)
        return super().create(prepared)


class PickingKitBarcodeBridge(models.Model):
    _inherit = "stock.picking"

    def _cb_get_groups(self) -> dict[str, bool]:
        flags = super()._cb_get_groups()
        flags["group_mrp_byproducts"] = self.env.user.has_group("mrp.group_mrp_byproducts")
        return flags

    def _cb_serialize_move_line(self, ml: Any, demand: float) -> dict[str, Any]:
        row = super()._cb_serialize_move_line(ml, demand)
        mv = ml.move_id
        row["is_kits"] = bool(ml.product_id.is_kits)
        row["bom_line_id"] = mv.bom_line_id.id if (mv and mv.bom_line_id) else False
        row["is_kit_component"] = bool(mv and mv.is_kit_component)
        return row

    def _cb_serialize_unreserved_move(self, move: Any) -> dict[str, Any]:
        row = super()._cb_serialize_unreserved_move(move)
        row["is_kits"] = bool(move.product_id.is_kits)
        row["bom_line_id"] = move.bom_line_id.id if move.bom_line_id else False
        row["is_kit_component"] = bool(move.is_kit_component)
        return row

    def _cb_extend_barcode_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        payload = super()._cb_extend_barcode_payload(payload)
        kit_boms = self.move_ids.mapped("bom_line_id.bom_id").filtered(
            lambda b: b.type == "phantom"
        )
        kit_prods = kit_boms.mapped("product_id") | kit_boms.mapped(
            "product_tmpl_id.product_variant_ids"
        )
        if kit_prods:
            payload["data"]["kit_products"] = [
                {"id": p.id, "is_kits": True, "name": p.display_name, "uom_id": p.uom_id.id}
                for p in kit_prods
            ]
        return payload

    def _cb_post_validate_kit_hook(self) -> dict[str, Any] | None:
        kit_moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and m.product_id.is_kits
            and not m.bom_line_id
        )
        if not kit_moves:
            return super()._cb_post_validate_kit_hook()
        before_ids = set(self.move_ids.ids)
        kit_moves.action_explode()
        if set(self.move_ids.ids) != before_ids:
            return {
                "data": self._get_stock_barcode_data(),
                "message": _(
                    "Kit lines were replaced with their component items. "
                    "Verify the components and validate again."
                ),
                "status": "kit_exploded",
            }
        return super()._cb_post_validate_kit_hook()


class PickingTypeMrpBarcodeBridge(models.Model):
    _inherit = "stock.picking.type"

    count_mo_confirmed = of.Integer(
        compute="_compute_count_mo_confirmed",
        string="Ready Manufacturing Orders",
    )

    def _compute_count_mo_confirmed(self) -> None:
        mo_types = self.filtered(lambda pt: pt.code == _MRP_CODE)
        for other in self - mo_types:
            other.count_mo_confirmed = 0
        if not mo_types:
            return
        grouped = self.env["mrp.production"]._read_group(
            domain=[
                ("picking_type_id", "in", mo_types.ids),
                ("state", "in", ("confirmed", "progress")),
                ("reservation_state", "=", "assigned"),
            ],
            groupby=["picking_type_id"],
            aggregates=["__count"],
        )
        totals = {pt.id: total for pt, total in grouped}
        for pt in mo_types:
            pt.count_mo_confirmed = totals.get(pt.id, 0)

    def _cb_is_barcode_code(self) -> bool:
        return bool(self.code == _MRP_CODE or super()._cb_is_barcode_code())

    def _can_scan_source_location(self) -> bool:
        self.ensure_one()
        return bool(self.env.user.has_group("stock.group_stock_multi_locations"))

    def _get_step_title(self, step_key: str) -> str:
        titles = self._cb_instruction_step_titles()
        return str(titles.get(step_key, ""))

    def _cb_instruction_step_titles(self) -> dict[str, Any]:
        titles = super()._cb_instruction_step_titles()
        if self.code == _MRP_CODE:
            titles.update(
                {
                    "lot": _("Scan a tracking number for tracked components"),
                    "product": _("Scan a component"),
                    "repeat": _("Scan another component or register finished output"),
                    "validate": _("Produce the completed manufacturing order"),
                }
            )
        return titles

    def action_open_barcode_picking_list(self) -> dict[str, Any]:
        self.ensure_one()
        if self.code == _MRP_CODE:
            action = self.env.ref("stock_barcode_mrp.mrp_action_kanban").read()[0]
            action["name"] = self.display_name
            action["display_name"] = self.display_name
            action["domain"] = [("picking_type_id", "=", self.id)]
            action["context"] = {
                "default_picking_type_id": self.id,
                "search_default_filter_ready": 1,
                "search_default_todo": 1,
            }
            return action
        return super().action_open_barcode_picking_list()

    @api.model
    def _disable_mrp_dest_location_scan(self) -> None:
        self.search([("code", "=", _MRP_CODE), ("restrict_scan_dest_location", "!=", "no")]).write(
            {"restrict_scan_dest_location": "no"}
        )


class ResConfigSettingsMrpBarcode(models.TransientModel):
    _inherit = "res.config.settings"

    def action_print_mrp_barcode_commands(self) -> dict[str, Any]:
        return {
            "target": "new",
            "type": "ir.actions.act_url",
            "url": (
                "/stock_barcode/print_inventory_commands"
                "?barcode_type=barcode_mrp_commands_and_operation_types"
            ),
        }

    def action_print_mrp_barcode_demo_sheet(self) -> dict[str, Any]:
        return {
            "target": "new",
            "type": "ir.actions.act_url",
            "url": "/stock_barcode/print_inventory_commands?barcode_type=mrp_demo_sheet",
        }
