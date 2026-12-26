# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import re
from typing import Any

from odoo import Command, _, api, fields, models
from odoo import fields as of
from odoo.exceptions import UserError

_GS1_GTIN_RE = re.compile(r"(?:\(01\)|^01)(\d{14})")
_MO_FIELDS: tuple[str, ...] = (
    "name",
    "state",
    "company_id",
    "user_id",
    "picking_type_id",
    "production_group_id",
    "backorder_ids",
    "product_id",
    "uom_id",
    "product_qty",
    "qty_producing",
    "lot_producing_ids",
    "use_create_components_lots",
    "finished_move_line_ids",
    "location_src_id",
    "location_dest_id",
    "production_location_id",
    "move_raw_ids",
    "move_raw_line_ids",
    "move_byproduct_ids",
    "move_byproduct_line_ids",
)


def _extract_search_token(raw_code: str) -> str:
    stripped = (raw_code or "").strip()
    gs1_hit = _GS1_GTIN_RE.search(stripped)
    return gs1_hit.group(1) if gs1_hit else stripped


def _optional_expiry_snapshot(prod: Any, lot: Any, line_rec: Any = None) -> dict[str, Any]:
    if "use_expiration_date" not in prod._fields:
        return {}
    raw_dt = (lot.expiration_date if lot else False) or (
        line_rec.expiration_date if line_rec and "expiration_date" in line_rec._fields else False
    )
    return {
        "expiration_date": fields.Datetime.to_string(raw_dt) if raw_dt else False,
        "expiration_time": int(prod.expiration_time or 0),
        "is_expired": bool(lot.product_expiry_alert) if lot else False,
        "use_expiration_date": bool(prod.use_expiration_date),
        "use_time": int(prod.use_time or 0),
    }


class ManufacturingOrderBarcode(models.Model):
    _inherit = "mrp.production"

    move_raw_line_ids = of.One2many(
        "stock.move.line",
        compute="_compute_barcode_move_lines",
        string="Raw Component Move Lines",
    )
    move_byproduct_line_ids = of.One2many(
        "stock.move.line",
        compute="_compute_barcode_move_lines",
        string="By-Product Move Lines",
    )
    is_completed = of.Boolean(
        compute="_compute_barcode_is_completed",
        string="Production Quantity Met",
    )
    backorder_ids = of.One2many(
        related="production_group_id.production_ids",
        string="Production Group Backorders",
        readonly=True,
    )

    @api.depends("move_raw_ids.move_line_ids", "move_finished_ids.move_line_ids")
    def _compute_barcode_move_lines(self) -> None:
        for order in self:
            order.move_raw_line_ids = order.move_raw_ids.mapped("move_line_ids")
            order.move_byproduct_line_ids = order.move_byproduct_ids.mapped("move_line_ids")

    @api.depends("qty_produced", "product_qty", "uom_id")
    def _compute_barcode_is_completed(self) -> None:
        for order in self:
            order.is_completed = bool(
                order.uom_id
                and order.product_qty > 0.0
                and order.uom_id.compare(order.qty_produced, order.product_qty) == 0
            )

    def _should_return_records(self) -> bool:
        if self.env.context.get("barcode_view"):
            return False
        parent_fn = getattr(super(), "_should_return_records", None)
        return bool(parent_fn()) if parent_fn else True

    def write(self, vals: dict[str, Any]) -> bool:
        ok = super().write(vals)
        if self.env.context.get("barcode_view") and "qty_producing" in vals:
            for order in self.filtered(lambda o: o.state not in ("draft", "cancel", "done")):
                order.with_context(barcode_view=True, skip_raw_moves=True)._change_producing()
        return ok

    @api.model
    def _cb_create_and_confirm(self, raw_vals: dict[str, Any]) -> Any:
        vals = dict(raw_vals)
        company_id = (
            vals.get("company_id")
            or self.env.context.get("default_company_id")
            or self.env.company.id
        )
        ptype_id = vals.get("picking_type_id") or self.env.context.get("default_picking_type_id")
        if not ptype_id:
            ptype = self.env["stock.picking.type"].search(
                [("code", "=", "mrp_operation"), ("company_id", "=", company_id)], limit=1
            )
            ptype_id = ptype.id
        vals["company_id"] = company_id
        if ptype_id:
            vals["picking_type_id"] = ptype_id
        prod = (
            self.env["product.product"].browse(int(vals["product_id"]))
            if vals.get("product_id")
            else self.env["product.product"]
        )
        if prod and not vals.get("uom_id"):
            vals["uom_id"] = prod.uom_id.id
        if prod and not vals.get("bom_id"):
            bom_map = self.env["mrp.bom"]._bom_find(
                prod,
                company_id=company_id,
                picking_type=self.env["stock.picking.type"].browse(ptype_id) if ptype_id else False,
            )
            matched_bom = bom_map.get(prod)
            if matched_bom:
                vals["bom_id"] = matched_bom.id
        vals.setdefault("product_qty", 1.0)
        order = self.with_company(company_id).create(vals)
        if order.state == "draft" and order.product_id:
            order.action_confirm()
        return order

    def action_open_barcode_client_action(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "params": {
                "active_id": self.id,
                "model": "mrp.production",
                "res_id": self.id,
            },
            "tag": "stock_barcode_client_action",
            "target": "fullscreen",
            "type": "ir.actions.client",
        }

    @api.model
    def _get_new_production_client_action(
        self, picking_type_id: int | None = None, company_id: int | None = None
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {}
        if picking_type_id:
            ctx["default_picking_type_id"] = int(picking_type_id)
        if company_id:
            ctx["default_company_id"] = int(company_id)
        return {
            "context": ctx,
            "params": {
                "context": ctx,
                "model": "mrp.production",
                "res_id": False,
            },
            "tag": "stock_barcode_client_action",
            "target": "fullscreen",
            "type": "ir.actions.client",
        }

    def set_lot_producing(self) -> dict[str, Any]:
        """Assign the next finished-product tracking lot or serial number from Barcode."""
        self.ensure_one()
        if self.product_tracking == "lot":
            if not self.lot_producing_ids:
                self.action_generate_serial()
        elif self.product_tracking == "serial":
            if self.product_qty == 1.0 and not self.lot_producing_ids:
                self.action_generate_serial()
            else:
                next_vals = self._prepare_stock_lot_values()
                self.lot_producing_ids = [Command.create(next_vals)]
                if self.qty_producing < len(self.lot_producing_ids):
                    self.barcode_update_qty_producing(float(len(self.lot_producing_ids)))
        return self._get_stock_barcode_data()

    def _scale_unpicked_production_moves(self, moves: Any, target_producing: float) -> None:
        if self.product_qty <= 0.0:
            return
        ratio = target_producing / self.product_qty
        ml_env = self.env["stock.move.line"]
        for move in moves:
            if move.state in ("done", "cancel") or move.additional:
                continue
            if move.picked or any(row.picked for row in move.move_line_ids):
                continue
            is_raw = bool(move.raw_material_production_id)
            if is_raw and move.with_context(barcode_view=True)._should_bypass_set_qty_producing():
                continue
            scaled = move.uom_id.round(move.product_uom_qty * ratio)
            if move.move_line_ids:
                first_line = move.move_line_ids[0]
                converted = move.uom_id._compute_quantity(scaled, first_line.uom_id)
                first_line.write({"quantity": max(0.0, converted)})
                if len(move.move_line_ids) > 1:
                    move.move_line_ids[1:].write({"quantity": 0.0})
            elif scaled > 0.0:
                create_vals: dict[str, Any] = {
                    "company_id": self.company_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "location_id": move.location_id.id,
                    "move_id": move.id,
                    "picked": False,
                    "product_id": move.product_id.id,
                    "quantity": scaled,
                    "uom_id": move.uom_id.id,
                }
                create_vals["production_id"] = self.id
                ml_env.create(create_vals)

    def barcode_update_qty_producing(self, qty_producing: float) -> dict[str, Any]:
        """Update qty_producing, scale unpicked non-bypassed moves, and sync output lines."""
        self.ensure_one()
        target = max(0.0, float(qty_producing or 0.0))
        self.with_context(barcode_view=True).write({"qty_producing": target})
        self._scale_unpicked_production_moves(self.move_raw_ids, target)
        self._scale_unpicked_production_moves(self.move_byproduct_ids, target)
        return {
            "finished_move_line_ids": self.finished_move_line_ids.ids,
            "payload": self._get_stock_barcode_data(),
        }

    def action_put_in_pack(
        self,
        move_line_ids: list[int] | None = None,
        package_id: int | None = None,
        package_type_id: int | None = None,
    ) -> dict[str, Any]:
        self.ensure_one()
        if self.state == "cancel":
            raise UserError(_("This manufacturing order has been cancelled and cannot be packed."))
        if not self.product_id or self.state == "draft":
            raise UserError(_("Scan or select a finished product before placing units in a pack."))
        if move_line_ids:
            allowed_lines = self.move_byproduct_line_ids | self.finished_move_line_ids
            candidates = allowed_lines.filtered(
                lambda r: r.id in move_line_ids and not r.result_package_id
            )
        else:
            candidates = self.finished_move_line_ids.filtered(
                lambda r: r.quantity > 0.0 and not r.result_package_id
            )
            if not candidates and self.qty_producing > 0.0:
                fin_move = self.move_finished_ids.filtered(
                    lambda m: m.product_id == self.product_id and m.state != "cancel"
                )[:1]
                if fin_move:
                    candidates = self.env["stock.move.line"].create(
                        {
                            "company_id": self.company_id.id,
                            "location_dest_id": self.location_dest_id.id,
                            "location_id": self.production_location_id.id,
                            "lot_id": self.lot_producing_ids[:1].id or False,
                            "move_id": fin_move.id,
                            "picked": True,
                            "product_id": self.product_id.id,
                            "production_id": self.id,
                            "quantity": self.qty_producing,
                            "uom_id": self.uom_id.id,
                        }
                    )
        if not candidates:
            raise UserError(_("Record a positive unpacked quantity before packing."))
        pkg_env = self.env["stock.package"]
        if package_id:
            package = pkg_env.browse(int(package_id))
        else:
            pkg_vals = {"package_type_id": int(package_type_id)} if package_type_id else {}
            package = pkg_env.create(pkg_vals)
        candidates.write({"result_package_id": package.id})
        payload = self._get_stock_barcode_data()
        payload["package"] = {"id": package.id, "name": package.name}
        return payload

    def cb_put_in_pack(self, move_line_ids: list[int] | None = None) -> dict[str, Any]:
        return self.action_put_in_pack(move_line_ids=move_line_ids)

    def action_generate_byproduct_lot(self, line_id: Any) -> dict[str, Any]:
        """Create and attach a fresh lot or serial number to a tracked by-product move line."""
        self.ensure_one()
        move_line = self.env["stock.move.line"]
        move = self.env["stock.move"]
        if isinstance(line_id, int):
            move_line = self.env["stock.move.line"].browse(line_id).exists()
            move = move_line.move_id
        elif isinstance(line_id, str) and line_id.startswith("move_"):
            move = self.env["stock.move"].browse(int(line_id.split("_", 1)[1])).exists()
        prod = move_line.product_id or move.product_id
        if not prod or prod.tracking not in ("lot", "serial"):
            raise UserError(_("Choose a tracked by-product line to generate a tracking number."))
        lot_seq = prod.lot_sequence_id if "lot_sequence_id" in prod._fields else False
        generated_name = (
            lot_seq.sudo().next_by_id()
            if lot_seq
            else self.env["ir.sequence"].sudo().next_by_code("stock.lot.serial")
        )
        if not generated_name:
            count = self.env["stock.lot"].search_count([("product_id", "=", prod.id)]) + 1
            generated_name = f"BYP-{self.id}-{count:04d}"
        new_lot = self.env["stock.lot"].create(
            {
                "company_id": self.company_id.id,
                "name": generated_name,
                "product_id": prod.id,
            }
        )
        if move_line:
            qty_val = move_line.quantity or (
                1.0 if prod.tracking == "serial" else move.product_uom_qty or 1.0
            )
            move_line.write({"lot_id": new_lot.id, "picked": True, "quantity": qty_val})
        elif move:
            qty_val = 1.0 if prod.tracking == "serial" else (move.product_uom_qty or 1.0)
            self.env["stock.move.line"].create(
                {
                    "company_id": self.company_id.id,
                    "location_dest_id": move.location_dest_id.id or self.location_dest_id.id,
                    "location_id": move.location_id.id or self.production_location_id.id,
                    "lot_id": new_lot.id,
                    "move_id": move.id,
                    "picked": True,
                    "product_id": prod.id,
                    "production_id": self.id,
                    "quantity": qty_val,
                    "uom_id": move.uom_id.id,
                }
            )
        return self._get_stock_barcode_data()

    def cb_save_mo_header(self, vals: dict[str, Any]) -> dict[str, Any]:
        if not self:
            prod_id = vals.get("product_id")
            if not prod_id:
                raise UserError(_("Select a finished product before confirming the order."))
            created = self._cb_create_and_confirm(
                {
                    "company_id": vals.get("company_id") or self.env.company.id,
                    "picking_type_id": vals.get("picking_type_id"),
                    "product_id": int(prod_id),
                    "product_qty": max(1.0, float(vals.get("product_qty") or 1.0)),
                    "uom_id": vals.get("uom_id") or False,
                }
            )
            return created._get_stock_barcode_data()
        self.ensure_one()
        if "lot_names" in vals:
            raw_names = [str(n).strip() for n in (vals.get("lot_names") or []) if str(n).strip()]
            if self.product_tracking == "serial" and len(set(raw_names)) != len(raw_names):
                raise UserError(_("Duplicate serial numbers are not permitted on the same order."))
            lot_ids: list[int] = []
            lot_env = self.env["stock.lot"]
            for label in raw_names:
                existing = lot_env.search(
                    [
                        ("name", "=", label),
                        ("product_id", "=", self.product_id.id),
                        ("company_id", "in", [False, self.company_id.id]),
                    ],
                    limit=1,
                )
                if not existing:
                    existing = lot_env.create(
                        {
                            "company_id": self.company_id.id,
                            "name": label,
                            "product_id": self.product_id.id,
                        }
                    )
                lot_ids.append(existing.id)
            self.lot_producing_ids = [Command.set(lot_ids)]
        if "qty_producing" in vals and vals["qty_producing"] is not None:
            self.barcode_update_qty_producing(float(vals["qty_producing"]))
        return self._get_stock_barcode_data()

    def cb_save_mo_line(self, vals: dict[str, Any]) -> dict[str, Any]:
        self.ensure_one()
        if self.state in ("done", "cancel"):
            raise UserError(_("This manufacturing order is already closed."))
        is_byproduct = bool(vals.get("is_byproduct") or vals.get("newByProduct"))
        line_id = vals.get("line_id")
        qty = max(0.0, float(vals.get("qty_done", 0.0)))
        product_id = int(vals["product_id"]) if vals.get("product_id") else False
        if product_id and product_id == self.product_id.id:
            role = _("by-product") if is_byproduct else _("component")
            raise UserError(
                _("The finished product of this order cannot be added as a %(role)s.", role=role)
            )

        lot_id = vals.get("lot_id") or False
        lot_name = (vals.get("lot_name") or "").strip()
        if lot_name and not lot_id and product_id:
            lot_env = self.env["stock.lot"]
            found = lot_env.search(
                [
                    ("name", "=", lot_name),
                    ("product_id", "=", product_id),
                    ("company_id", "in", [False, self.company_id.id]),
                ],
                limit=1,
            )
            if found:
                lot_id = found.id
            elif is_byproduct or self.use_create_components_lots:
                lot_payload: dict[str, Any] = {
                    "company_id": self.company_id.id,
                    "name": lot_name,
                    "product_id": product_id,
                }
                if "expiration_date" in lot_env._fields and vals.get("expiration_date"):
                    stamp = str(vals["expiration_date"]).strip().replace("T", " ")
                    lot_payload["expiration_date"] = f"{stamp}:00" if len(stamp) == 16 else stamp
                lot_id = lot_env.create(lot_payload).id
            else:
                raise UserError(
                    _(
                        "Creating new component tracking numbers is disabled "
                        "for this operation type."
                    )
                )

        write_vals: dict[str, Any] = {"picked": qty > 0.0, "quantity": qty}
        for key in ("location_id", "location_dest_id", "result_package_id", "uom_id"):
            if key in vals and vals[key] is not None:
                if key == "result_package_id" and not is_byproduct:
                    continue
                write_vals[key] = vals[key] or False
        if "expiration_date" in self.env["stock.move.line"]._fields and vals.get("expiration_date"):
            stamp = str(vals["expiration_date"]).strip().replace("T", " ")
            write_vals["expiration_date"] = f"{stamp}:00" if len(stamp) == 16 else stamp
        if lot_id:
            write_vals["lot_id"] = lot_id
            write_vals["lot_name"] = False
        elif lot_name:
            write_vals["lot_name"] = lot_name

        if isinstance(line_id, int):
            existing_ml = self.env["stock.move.line"].browse(line_id).exists()
            if existing_ml and (
                existing_ml.move_id.raw_material_production_id == self
                or existing_ml.move_id.production_id == self
                or existing_ml.production_id == self
            ):
                existing_ml.with_context(mark_picked=qty > 0.0).write(write_vals)
                return self._get_stock_barcode_data()

        move = self.env["stock.move"]
        if isinstance(line_id, str) and line_id.startswith("move_"):
            move = self.env["stock.move"].browse(int(line_id.split("_", 1)[1])).exists()
        if not product_id and move:
            product_id = move.product_id.id
        if not product_id:
            raise UserError(_("Choose a product before saving the line."))
        if product_id == self.product_id.id:
            raise UserError(_("The finished product cannot be added as a component or by-product."))
        prod = self.env["product.product"].browse(product_id)
        if not move:
            move_vals: dict[str, Any] = {
                "additional": True,
                "company_id": self.company_id.id,
                "location_dest_id": (
                    vals.get("location_dest_id") or self.location_dest_id.id
                    if is_byproduct
                    else self.production_location_id.id
                ),
                "location_id": (
                    self.production_location_id.id
                    if is_byproduct
                    else vals.get("location_id") or self.location_src_id.id
                ),
                "product_id": prod.id,
                "product_uom_qty": 0.0,
                "uom_id": vals.get("uom_id") or prod.uom_id.id,
            }
            if is_byproduct:
                move_vals["production_id"] = self.id
            else:
                move_vals["raw_material_production_id"] = self.id
            move = self.env["stock.move"].create(move_vals)
            move._action_confirm()
        create_vals = {
            "company_id": self.company_id.id,
            "location_dest_id": vals.get("location_dest_id") or move.location_dest_id.id,
            "location_id": vals.get("location_id") or move.location_id.id,
            "move_id": move.id,
            "product_id": prod.id,
            "uom_id": vals.get("uom_id") or move.uom_id.id,
            **write_vals,
        }
        create_vals["production_id"] = self.id
        self.env["stock.move.line"].with_context(
            barcode_view=True, newByProduct=is_byproduct, mark_picked=qty > 0.0
        ).create(create_vals)
        return self._get_stock_barcode_data()

    def cb_delete_mo_line(self, line_id: Any) -> dict[str, Any]:
        self.ensure_one()
        if isinstance(line_id, int):
            ml = self.env["stock.move.line"].browse(line_id).exists()
            if ml and (
                ml.move_id.raw_material_production_id == self
                or ml.move_id.production_id == self
                or ml.production_id == self
            ):
                ml.unlink()
        return self._get_stock_barcode_data()

    def _cb_get_scrap_context(self) -> dict[str, Any]:
        """Scrap form defaults: a done order is scrapped from its destination location
        (where finished products were produced), otherwise from the working location."""
        self.ensure_one()
        source_location = self.location_dest_id if self.state == "done" else self.location_src_id
        return {
            "default_location_id": source_location.id,
            "default_location_dest_id": self.company_id.scrap_location_id.id,
            "default_quantity": 1.0,
            "default_is_scrap": True,
        }

    def _cb_package_labels(self) -> list[dict[str, Any]]:
        """Deduplicated destination-package labels derived from the finished move lines.

        Each distinct destination package name and the No Package label appear once, in
        first-seen order, when at least one finished line has a destination package.
        """
        labels: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        no_package_seen = False
        packed_lines = self.finished_move_line_ids.filtered(lambda ml: ml.result_package_id)
        if not packed_lines:
            return labels
        for line in self.finished_move_line_ids:
            pkg = line.result_package_id
            if pkg:
                if pkg.id not in seen_ids:
                    seen_ids.add(pkg.id)
                    labels.append({"id": pkg.id, "name": pkg.name})
            elif not no_package_seen:
                no_package_seen = True
                labels.append({"id": False, "name": _("No Package"), "no_package": True})
        return labels

    def cb_scrap_mo_product(self, product_id: int, quantity: float) -> dict[str, Any]:
        self.ensure_one()
        prod = self.env["product.product"].browse(int(product_id))
        qty = float(quantity or 0.0)
        if not prod.exists() or qty <= 0.0:
            raise UserError(_("Choose a product and a positive quantity to scrap."))
        scrap_loc = self.company_id.scrap_location_id or self.env["stock.location"].search(
            [("usage", "=", "inventory"), ("company_id", "in", [False, self.company_id.id])],
            limit=1,
        )
        if not scrap_loc:
            raise UserError(_("No scrap location is configured for this company."))
        source_location = self.location_dest_id if self.state == "done" else self.location_src_id
        scrap_move = self.env["stock.move"].create(
            {
                "company_id": self.company_id.id,
                "is_scrap": True,
                "location_dest_id": scrap_loc.id,
                "location_id": source_location.id,
                "origin": self.name,
                "product_id": prod.id,
                "product_uom_qty": qty,
                "quantity": qty,
                "uom_id": prod.uom_id.id,
            }
        )
        scrap_move._action_scrap()
        return self._get_stock_barcode_data()

    def cb_validate_production(self) -> dict[str, Any]:
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return {"data": self._get_stock_barcode_data(), "status": "done"}
        if self.state not in ("confirmed", "progress", "to_close"):
            raise UserError(_("Only active manufacturing orders can be produced."))
        if self.qty_producing <= 0.0:
            if not self.picking_type_id.barcode_validation_full:
                raise UserError(
                    _("Record produced items before closing this manufacturing order.")
                )
            self.barcode_update_qty_producing(self.product_qty)
        ctx = dict(self.env.context, barcode_view=True, from_stock_barcode=True, skip_sms=True)
        outcome = self.with_context(ctx).button_mark_done()
        if isinstance(outcome, dict):
            nested_ctx = dict(outcome.get("context") or {}, barcode_view=True)
            outcome["context"] = nested_ctx
            return {"action": outcome, "data": self._get_stock_barcode_data(), "status": "action"}
        return {"state": self.state, "status": "done"}

    def action_cancel_from_barcode(self) -> dict[str, Any]:
        self.ensure_one()
        wizard = self.env["stock_barcode.cancel.operation"].create({"production_id": self.id})
        return {
            "name": _("Cancel Manufacturing Order"),
            "res_id": wizard.id,
            "res_model": "stock_barcode.cancel.operation",
            "target": "new",
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "views": [[False, "form"]],
        }

    def action_print_finished_label_pdf(self) -> Any:
        self.ensure_one()
        return self.env["mrp.finished.product.label.layout"]._process_finished_product_labels(
            self, "pdf"
        )

    def action_print_finished_label_zpl(self) -> Any:
        self.ensure_one()
        return self.env["mrp.finished.product.label.layout"]._process_finished_product_labels(
            self, "zpl"
        )

    def cb_get_mo_line_edit_context(
        self, product_id: int, location_id: int | None = None
    ) -> dict[str, Any]:
        self.ensure_one()
        prod = self.env["product.product"].browse(int(product_id)) if product_id else None
        quants_out: list[dict[str, Any]] = []
        if prod and prod.exists():
            domain: list[Any] = [
                ("product_id", "=", prod.id),
                ("quantity", ">", 0.0),
                ("location_id.usage", "=", "internal"),
                ("company_id", "in", [self.company_id.id]),
            ]
            if self.location_src_id and self.location_src_id.usage == "internal":
                domain.append(("location_id", "child_of", self.location_src_id.id))
            for q in self.env["stock.quant"].search(domain, limit=30):
                avail = max(0.0, q.quantity - q.reserved_quantity)
                quants_out.append(
                    {
                        "available_quantity": round(avail, 2),
                        "id": q.id,
                        "location_id": q.location_id.id,
                        "location_name": q.location_id.complete_name,
                        "lot_id": q.lot_id.id or False,
                        "lot_name": q.lot_id.name if q.lot_id else "",
                        "owner_id": q.owner_id.id or False,
                        "owner_name": q.owner_id.display_name if q.owner_id else "",
                        "package_id": q.package_id.id or False,
                        "package_name": q.package_id.name if q.package_id else "",
                        "quantity": round(q.quantity, 2),
                        "uom_name": q.uom_id.name,
                    }
                )
        return {"packaging_uoms": [], "quants": quants_out}

    @api.model
    def cb_search_mo_products(
        self,
        order_id: int | bool = False,
        query: str = "",
        exclude_finished: bool = True,
        company_id: int | bool = False,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        order = self.browse(int(order_id)) if order_id else self.browse()
        comp_id = (
            order.company_id.id
            if order
            else (int(company_id) if company_id else self.env.company.id)
        )
        domain: list[Any] = [
            ("type", "=", "consu"),
            ("company_id", "in", [False, comp_id]),
        ]
        if exclude_finished and order and order.product_id:
            domain.append(("id", "!=", order.product_id.id))
        if query:
            domain += [
                "|",
                "|",
                ("name", "ilike", query),
                ("default_code", "ilike", query),
                ("barcode", "ilike", query),
            ]
        items = self.env["product.product"].search(domain, limit=limit)
        return [self.env["stock.picking"]._cb_serialize_search_product(p) for p in items]

    @api.model
    def filter_on_barcode(
        self, barcode: str, picking_type_id: int | None = None
    ) -> dict[str, Any]:
        """Filter ready manufacturing orders by reference, finished product, or raw component."""
        raw = (barcode or "").strip()
        if not raw:
            return {
                "warning": {
                    "message": _("Scan a manufacturing order or product barcode to filter."),
                    "title": _("Empty barcode"),
                }
            }
        base_dom: list[Any] = [
            ("company_id", "in", self.env.companies.ids),
            ("state", "in", ("confirmed", "progress", "to_close")),
            ("reservation_state", "=", "assigned"),
        ]
        if picking_type_id:
            base_dom.append(("picking_type_id", "=", int(picking_type_id)))
        matched = self.search(base_dom + [("name", "=", raw)])
        if not matched:
            token = _extract_search_token(raw)
            prod = self.env["product.product"]._cb_find_by_barcode(token)
            if not prod and token != raw:
                prod = self.env["product.product"]._cb_find_by_barcode(raw)
            if prod:
                matched = self.search(
                    base_dom
                    + [
                        "|",
                        ("product_id", "=", prod.id),
                        ("move_raw_ids.product_id", "=", prod.id),
                    ]
                )
        if matched:
            return {"count": len(matched), "production_ids": matched.ids}
        return {
            "warning": {
                "message": _(
                    "No ready manufacturing order matches '%(code)s'. "
                    "Scan a product or order barcode.",
                    code=raw,
                ),
                "title": _("No matching order"),
            }
        }

    def _get_fields_stock_barcode(self) -> list[str]:
        return list(_MO_FIELDS)

    def _cb_get_mo_groups(self) -> dict[str, bool]:
        flags = self.env["stock.picking"]._cb_get_groups()
        flags["group_mrp_byproducts"] = self.env.user.has_group("mrp.group_mrp_byproducts")
        return flags

    def _cb_serialize_mo(self) -> dict[str, Any]:
        if not self:
            company_id = self.env.context.get("default_company_id") or self.env.company.id
            ptype_id = self.env.context.get("default_picking_type_id")
            ptype = (
                self.env["stock.picking.type"].browse(int(ptype_id))
                if ptype_id
                else self.env["stock.picking.type"].search(
                    [("code", "=", "mrp_operation"), ("company_id", "=", company_id)], limit=1
                )
            )
            return {
                "backorder_ids": [],
                "company_id": company_id,
                "id": False,
                "is_completed": False,
                "is_manufacturing": True,
                "location_dest_id": ptype.default_location_dest_id.id if ptype else False,
                "location_dest_name": ptype.default_location_dest_id.complete_name if ptype else "",
                "location_id": ptype.default_location_src_id.id if ptype else False,
                "location_name": ptype.default_location_src_id.complete_name if ptype else "",
                "lot_producing_ids": [],
                "name": _("New Manufacturing Order"),
                "origin": "",
                "partner_name": "",
                "picking_type_code": "mrp_operation",
                "picking_type_id": ptype.id if ptype else False,
                "picking_type_name": ptype.name if ptype else _("Manufacturing"),
                "print_actions": [],
                "product_barcode": "",
                "product_code": "",
                "product_id": False,
                "product_name": "",
                "product_qty": 1.0,
                "product_tracking": "none",
                "production_group_id": False,
                "production_location_id": False,
                "qty_produced": 0.0,
                "qty_producing": 0.0,
                "result_packages": [],
                "scrap_context": {"default_location_id": False, "default_quantity": 1.0},
                "can_scrap": False,
                "show_allocation": False,
                "state": "draft",
                "uom_id": False,
                "uom_name": "",
                "use_create_components_lots": (
                    bool(ptype.use_create_components_lots) if ptype else False
                ),
                "use_create_lots": bool(ptype.use_create_lots) if ptype else True,
                "use_existing_lots": bool(ptype.use_existing_lots) if ptype else True,
            }
        self.ensure_one()
        prod = self.product_id
        ptype = self.picking_type_id
        return {
            "backorder_ids": (self.backorder_ids - self).ids,
            "company_id": self.company_id.id,
            "id": self.id,
            "is_completed": bool(self.is_completed),
            "is_manufacturing": True,
            "location_dest_id": self.location_dest_id.id,
            "location_dest_name": self.location_dest_id.complete_name,
            "location_id": self.location_src_id.id,
            "location_name": self.location_src_id.complete_name,
            "lot_producing_ids": [
                {"id": lot.id, "name": lot.name} for lot in self.lot_producing_ids
            ],
            "name": self.name,
            "origin": "",
            "partner_name": "",
            "picking_type_code": "mrp_operation",
            "picking_type_id": ptype.id,
            "picking_type_name": ptype.name,
            "print_actions": [],
            "product_barcode": prod.barcode or "",
            "product_code": prod.default_code or "",
            "product_id": prod.id,
            "product_name": prod.name,
            "product_qty": round(self.product_qty, 4),
            "product_tracking": prod.tracking if prod.tracking in ("lot", "serial") else "none",
            "production_group_id": self.production_group_id.id or False,
            "production_location_id": self.production_location_id.id,
            "qty_produced": round(self.qty_produced, 4),
            "qty_producing": round(self.qty_producing, 4),
            "result_packages": self._cb_package_labels(),
            "scrap_context": self._cb_get_scrap_context(),
            "can_scrap": bool(self.state and self.state not in ("draft", "cancel")),
            "show_allocation": bool(self.product_qty > 0.0),
            "state": self.state,
            "uom_id": self.uom_id.id,
            "uom_name": self.uom_id.name,
            "use_create_components_lots": bool(self.use_create_components_lots),
            "use_create_lots": bool(ptype.use_create_lots),
            "use_existing_lots": bool(ptype.use_existing_lots),
            "user_id": self.user_id.id or False,
        }

    def _cb_serialize_mo_move_set(
        self, moves: Any, is_byproduct: bool = False
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        ptype = self.picking_type_id
        for move in moves.filtered(lambda m: m.state != "cancel"):
            prod = move.product_id
            tracking = prod.tracking if prod.tracking in ("lot", "serial") else "none"
            img_128 = f"/web/image/product.product/{prod.id}/image_128" if prod.image_128 else ""
            img_full = f"/web/image/product.product/{prod.id}/image_1920" if prod.image_128 else ""
            if move.move_line_ids:
                line_count = len(move.move_line_ids)
                for ml in move.move_line_ids:
                    demand = (
                        move.uom_id._compute_quantity(move.product_uom_qty, ml.uom_id)
                        if line_count == 1
                        else ml.quantity
                    )
                    show_lot = bool(ml.picked or ptype.show_reserved_sns or is_byproduct)
                    lot_rec = ml.lot_id if show_lot else self.env["stock.lot"]
                    lot_label = (
                        (lot_rec.name if lot_rec else (ml.lot_name or "")) if show_lot else ""
                    )
                    qty_val = ml.quantity if ml.picked else 0.0
                    row: dict[str, Any] = {
                        "bom_line_id": move.bom_line_id.id if move.bom_line_id else False,
                        "can_delete": True,
                        "check_state": getattr(ml, "check_state", "no_checks") or "no_checks",
                        "demand": round(demand, 4),
                        "description_picking": "",
                        "formatted_product_barcode": ml.formatted_product_barcode,
                        "has_image": bool(prod.image_128),
                        "hide_lot": bool(ml.hide_lot),
                        "hide_lot_name": bool(ml.hide_lot_name),
                        "id": ml.id,
                        "image_full_url": img_full,
                        "image_url": img_128,
                        "is_byproduct": is_byproduct,
                        "is_reserved": bool(move.product_uom_qty > 0.0),
                        "location_barcode": ml.location_id.barcode or "",
                        "location_dest_barcode": ml.location_dest_id.barcode or "",
                        "location_dest_id": ml.location_dest_id.id,
                        "location_dest_name": ml.location_dest_id.complete_name,
                        "location_id": ml.location_id.id,
                        "location_name": ml.location_id.complete_name,
                        "location_processed": False,
                        "lot_id": lot_rec.id or False,
                        "lot_name": lot_label,
                        "move_id": move.id,
                        "outermost_result_package_id": False,
                        "outermost_result_package_name": "",
                        "owner_id": False,
                        "owner_name": "",
                        "package_id": False,
                        "package_name": "",
                        "packaging_uom_name": "",
                        "packaging_uom_qty": 0.0,
                        "picked": bool(ml.picked),
                        "picking_id": False,
                        "product_barcode": prod.barcode or "",
                        "product_code": prod.default_code or "",
                        "product_id": prod.id,
                        "product_name": prod.name,
                        "product_tracking": tracking,
                        "qty_done": round(qty_val, 4),
                        "result_package_id": ml.result_package_id.id if is_byproduct else False,
                        "result_package_name": (
                            ml.result_package_id.name
                            if (is_byproduct and ml.result_package_id)
                            else ""
                        ),
                        "state": ml.state,
                        "uom_id": ml.uom_id.id,
                        "uom_name": ml.uom_id.name,
                    }
                    row.update(_optional_expiry_snapshot(prod, lot_rec, ml))
                    rows.append(row)
            else:
                row = {
                    "bom_line_id": move.bom_line_id.id if move.bom_line_id else False,
                    "can_delete": False,
                    "check_state": "no_checks",
                    "demand": round(move.product_uom_qty, 4),
                    "description_picking": "",
                    "formatted_product_barcode": (
                        f"[{prod.barcode}]" if prod.barcode else _("No Barcode")
                    ),
                    "has_image": bool(prod.image_128),
                    "hide_lot": False,
                    "hide_lot_name": not (is_byproduct or self.use_create_components_lots),
                    "id": f"move_{move.id}",
                    "image_full_url": img_full,
                    "image_url": img_128,
                    "is_byproduct": is_byproduct,
                    "is_reserved": True,
                    "location_barcode": move.location_id.barcode or "",
                    "location_dest_barcode": move.location_dest_id.barcode or "",
                    "location_dest_id": move.location_dest_id.id,
                    "location_dest_name": move.location_dest_id.complete_name,
                    "location_id": move.location_id.id,
                    "location_name": move.location_id.complete_name,
                    "location_processed": False,
                    "lot_id": False,
                    "lot_name": "",
                    "move_id": move.id,
                    "outermost_result_package_id": False,
                    "outermost_result_package_name": "",
                    "owner_id": False,
                    "owner_name": "",
                    "package_id": False,
                    "package_name": "",
                    "packaging_uom_name": "",
                    "packaging_uom_qty": 0.0,
                    "picked": False,
                    "picking_id": False,
                    "product_barcode": prod.barcode or "",
                    "product_code": prod.default_code or "",
                    "product_id": prod.id,
                    "product_name": prod.name,
                    "product_tracking": tracking,
                    "qty_done": 0.0,
                    "result_package_id": False,
                    "result_package_name": "",
                    "state": move.state,
                    "uom_id": move.uom_id.id,
                    "uom_name": move.uom_id.name,
                }
                row.update(_optional_expiry_snapshot(prod, self.env["stock.lot"], None))
                rows.append(row)
        return rows

    def _get_stock_barcode_data(self) -> dict[str, Any]:
        header = self._cb_serialize_mo()
        company = self.company_id if self else self.env["res.company"].browse(header["company_id"])
        ptype = (
            self.env["stock.picking.type"].browse(header["picking_type_id"])
            if header["picking_type_id"]
            else self.env["stock.picking.type"]
        )
        icp = self.env["ir.config_parameter"].sudo()
        raw_lines = (
            self._cb_serialize_mo_move_set(self.move_raw_ids, is_byproduct=False) if self else []
        )
        byproduct_lines = (
            self._cb_serialize_mo_move_set(self.move_byproduct_ids, is_byproduct=True)
            if self
            else []
        )
        internal_locs = self.env["stock.location"].search(
            [("usage", "=", "internal"), ("company_id", "in", [False, company.id])]
        )
        src_ids = (
            self.env["stock.location"]
            .search([("id", "child_of", self.location_src_id.id), ("usage", "=", "internal")])
            .ids
            if self and self.location_src_id
            else []
        )
        uoms = self.env["uom.uom"].search([], limit=200)
        pkgs = self.env["stock.package"].search(
            [("company_id", "in", [False, company.id])], limit=200
        )
        nomenclature = company.nomenclature_id
        form_view = self.env.ref("stock_barcode_mrp.mrp_barcode_form", raise_if_not_found=False)
        data = {
            "byproduct_lines": byproduct_lines,
            "config": {
                "barcode_allow_extra_product": (
                    bool(ptype.barcode_allow_extra_product) if ptype else True
                ),
                "barcode_separator_regex": icp.get_str(
                    "stock_barcode.barcode_separator_regex", "[;,]"
                ),
                "barcode_validation_after_dest_location": False,
                "barcode_validation_all_product_packed": (
                    bool(ptype.barcode_validation_all_product_packed) if ptype else False
                ),
                "barcode_validation_full": bool(ptype.barcode_validation_full) if ptype else True,
                "delay_between_scan": icp.get_int("stock_barcode.delay_between_scan", 2000) or 2000,
                "mute_sound": icp.get_bool("stock_barcode.mute_sound_notifications", False),
                "restrict_put_in_pack": ptype.restrict_put_in_pack if ptype else "optional",
                "restrict_scan_dest_location": "no",
                "restrict_scan_product": bool(ptype.restrict_scan_product) if ptype else False,
                "restrict_scan_source_location": (
                    ptype.restrict_scan_source_location if ptype else "no"
                ),
                "restrict_scan_tracking_number": (
                    ptype.restrict_scan_tracking_number if ptype else "optional"
                ),
                "show_reserved_sns": bool(ptype.show_reserved_sns) if ptype else False,
            },
            "dest_location_ids": [header["location_dest_id"]] if header["location_dest_id"] else [],
            "fields": self._get_fields_stock_barcode(),
            "lines": raw_lines,
            "locations": [
                {
                    "barcode": loc.barcode or "",
                    "id": loc.id,
                    "name": loc.complete_name,
                    "usage": loc.usage,
                }
                for loc in internal_locs
            ],
            "model": "mrp.production",
            "nomenclature": {
                "id": nomenclature.id if nomenclature else False,
                "is_gs1": bool(
                    nomenclature and getattr(nomenclature, "is_gs1_nomenclature", False)
                ),
                "name": nomenclature.name if nomenclature else "",
            },
            "owners": [],
            "packages": [{"id": p.id, "name": p.name} for p in pkgs],
            "picking": header,
            "res_id": self.id if self else False,
            "source_location_ids": src_ids,
            "uoms": [{"factor": u.factor, "id": u.id, "name": u.name} for u in uoms],
            "views": {"mrp_barcode_form": form_view.id if form_view else False},
        }
        return {"data": data, "groups": self._cb_get_mo_groups()}
