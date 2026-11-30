# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def action_open_barcode_scanner(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "complete_stock_barcode_app",
            "name": self.env._("Barcode: %s", self.name),
            "params": {"picking_id": self.id},
        }

    @api.model
    def _barcode_find_product(self, code):
        """Resolve a scanned barcode via main barcode, multi-barcode list, or SKU."""
        Product = self.env["product.product"]
        product = Product.search([("barcode", "=", code)], limit=1)
        if not product and "product.barcode" in self.env:
            multi = self.env["product.barcode"].search([("name", "=", code)], limit=1)
            product = multi.product_id
        if not product:
            product = Product.search([("default_code", "=", code)], limit=1)
        return product

    @api.model
    def _barcode_record_scan(
        self,
        barcode,
        matched_kind,
        message,
        picking=None,
        product=None,
        location=None,
        quantity_delta=0.0,
    ):
        self.env["complete.barcode.scan.log"].sudo().create({
            "barcode": barcode,
            "matched_kind": matched_kind,
            "picking_id": picking.id if picking else False,
            "product_id": product.id if product else False,
            "location_id": location.id if location else False,
            "quantity_delta": quantity_delta,
            "message": message,
            "company_id": picking.company_id.id if picking else self.env.company.id,
        })

    @api.model
    def complete_barcode_dashboard(self):
        """Return operation type cards with ready transfer counts and open pickings."""
        self.check_access("read")
        company = self.env.company
        types = self.env["stock.picking.type"].search(
            [("company_id", "in", [company.id, False])],
            order="sequence, id",
        )
        type_cards = []
        for ptype in types:
            ready_count = self.search_count([
                ("picking_type_id", "=", ptype.id),
                ("state", "in", ("assigned", "confirmed", "waiting")),
            ])
            type_cards.append({
                "id": ptype.id,
                "name": ptype.name,
                "code": ptype.code,
                "warehouse_name": ptype.warehouse_id.name or "",
                "ready_count": ready_count,
                "barcode": ptype.barcode or "",
            })
        recent = self.search(
            [
                ("company_id", "=", company.id),
                ("state", "in", ("assigned", "confirmed", "waiting")),
            ],
            order="scheduled_date asc, id desc",
            limit=20,
        )
        return {
            "company_name": company.name,
            "operation_types": type_cards,
            "ready_pickings": [self._barcode_picking_summary(p) for p in recent],
        }

    @api.model
    def _barcode_picking_summary(self, picking):
        return {
            "id": picking.id,
            "name": picking.name,
            "origin": picking.origin or "",
            "state": picking.state,
            "partner_name": picking.partner_id.display_name or "",
            "picking_type_id": picking.picking_type_id.id,
            "picking_type_name": picking.picking_type_id.name,
            "picking_type_code": picking.picking_type_id.code,
            "scheduled_date": (
                picking.scheduled_date.strftime("%Y-%m-%d %H:%M")
                if picking.scheduled_date
                else ""
            ),
            "line_count": len(picking.move_ids),
        }

    @api.model
    def complete_barcode_list_pickings(self, picking_type_id=False, search_term=""):
        """List open transfers for an operation type or search query."""
        self.check_access("read")
        domain = [
            ("company_id", "=", self.env.company.id),
            ("state", "not in", ("done", "cancel")),
        ]
        if picking_type_id:
            domain.append(("picking_type_id", "=", int(picking_type_id)))
        if search_term:
            domain.extend([
                "|",
                ("name", "ilike", search_term),
                ("origin", "ilike", search_term),
            ])
        pickings = self.search(domain, order="scheduled_date asc, id desc", limit=50)
        return [self._barcode_picking_summary(p) for p in pickings]

    @api.model
    def complete_barcode_get_picking_state(self, picking_id):
        """Serialize full picking header and move lines for the scanner UI."""
        picking = self.browse(int(picking_id)).exists()
        if not picking:
            raise UserError(self.env._("Transfer not found."))
        picking.check_access("read")

        lines = []
        for ml in picking.move_line_ids:
            demand = ml.move_id.product_uom_qty if ml.move_id else ml.quantity
            lines.append({
                "id": ml.id,
                "move_id": ml.move_id.id if ml.move_id else False,
                "product_id": ml.product_id.id,
                "product_name": ml.product_id.display_name,
                "barcode": ml.product_id.barcode or "",
                "default_code": ml.product_id.default_code or "",
                "tracking": ml.product_id.tracking,
                "lot_id": ml.lot_id.id if ml.lot_id else False,
                "lot_name": ml.lot_id.name if ml.lot_id else (ml.lot_name or ""),
                "package_name": ml.result_package_id.name if ml.result_package_id else "",
                "location_id": ml.location_id.id,
                "location_name": ml.location_id.complete_name,
                "location_dest_id": ml.location_dest_id.id,
                "location_dest_name": ml.location_dest_id.complete_name,
                "demand_qty": float(demand or 0.0),
                "done_qty": float(ml.quantity or 0.0),
                "picked": bool(ml.picked),
                "uom_name": ml.uom_id.name or "",
            })

        # Include unreserved moves that do not yet have move lines
        seen_moves = {ln["move_id"] for ln in lines if ln["move_id"]}
        for move in picking.move_ids:
            if move.id in seen_moves or move.state == "cancel":
                continue
            lines.append({
                "id": False,
                "move_id": move.id,
                "product_id": move.product_id.id,
                "product_name": move.product_id.display_name,
                "barcode": move.product_id.barcode or "",
                "default_code": move.product_id.default_code or "",
                "tracking": move.product_id.tracking,
                "lot_id": False,
                "lot_name": "",
                "package_name": "",
                "location_id": move.location_id.id,
                "location_name": move.location_id.complete_name,
                "location_dest_id": move.location_dest_id.id,
                "location_dest_name": move.location_dest_id.complete_name,
                "demand_qty": float(move.product_uom_qty or 0.0),
                "done_qty": 0.0,
                "picked": False,
                "uom_name": move.uom_id.name or "",
            })

        total_demand = sum(m.product_uom_qty for m in picking.move_ids if m.state != "cancel")
        total_done = sum(ml.quantity for ml in picking.move_line_ids if ml.picked)
        return {
            "id": picking.id,
            "name": picking.name,
            "origin": picking.origin or "",
            "state": picking.state,
            "partner_name": picking.partner_id.display_name or "",
            "picking_type_name": picking.picking_type_id.name,
            "picking_type_code": picking.picking_type_id.code,
            "location_id": picking.location_id.id,
            "location_name": picking.location_id.complete_name,
            "location_dest_id": picking.location_dest_id.id,
            "location_dest_name": picking.location_dest_id.complete_name,
            "total_demand": float(total_demand),
            "total_done": float(total_done),
            "lines": lines,
        }

    def _barcode_increment_product(self, product, qty=1.0, lot=None, active_location=None):
        """Increment or create a move line for ``product`` inside this picking."""
        self.ensure_one()
        is_incoming = self.picking_type_id.code == "incoming"
        src_loc = (
            active_location
            if (active_location and not is_incoming)
            else self.location_id
        )
        dst_loc = (
            active_location
            if (active_location and is_incoming)
            else self.location_dest_id
        )

        # Match an existing unpicked or open move line first
        candidates = self.move_line_ids.filtered(lambda ml: ml.product_id == product)
        if lot:
            exact_lot = candidates.filtered(
                lambda ml: ml.lot_id == lot or ml.lot_name == lot.name
            )
            empty_lot = candidates.filtered(lambda ml: not ml.lot_id and not ml.lot_name)
            target = (exact_lot or empty_lot)[:1]
        else:
            unpicked = candidates.filtered(lambda ml: not ml.picked)
            target = (unpicked or candidates)[:1]

        if target:
            vals = {"picked": True}
            if not target.picked and target.quantity:
                vals["quantity"] = qty
            else:
                vals["quantity"] = float(target.quantity or 0.0) + qty
            if lot:
                vals["lot_id"] = lot.id
                vals["lot_name"] = lot.name
            if active_location:
                if is_incoming:
                    vals["location_dest_id"] = active_location.id
                else:
                    vals["location_id"] = active_location.id
            target.write(vals)
            return target

        move = self.move_ids.filtered(
            lambda m: m.product_id == product and m.state != "cancel"
        )[:1]
        if not move:
            move = self.env["stock.move"].create({
                "picking_id": self.id,
                "product_id": product.id,
                "product_uom_qty": 0.0,
                "uom_id": product.uom_id.id,
                "location_id": src_loc.id,
                "location_dest_id": dst_loc.id,
                "company_id": self.company_id.id,
            })
        ml_vals = {
            "picking_id": self.id,
            "move_id": move.id,
            "product_id": product.id,
            "uom_id": product.uom_id.id,
            "location_id": src_loc.id,
            "location_dest_id": dst_loc.id,
            "quantity": qty,
            "picked": True,
            "company_id": self.company_id.id,
        }
        if lot:
            ml_vals["lot_id"] = lot.id
            ml_vals["lot_name"] = lot.name
        return self.env["stock.move.line"].create(ml_vals)

    @api.model
    def complete_barcode_scan(self, picking_id, barcode, active_location_id=False):
        """Process a scanned command, location, package, lot, or product barcode."""
        code = (barcode or "").strip()
        picking = self.browse(int(picking_id)).exists()
        if not picking:
            raise UserError(self.env._("Transfer not found."))
        picking.check_access("write")
        if not code:
            return {
                "status": "warning",
                "matched_kind": "unknown",
                "message": self.env._("Empty barcode ignored."),
                "picking": self.complete_barcode_get_picking_state(picking.id),
            }

        # 1. Command barcodes
        upper = code.upper()
        if upper == "O-CMD.VALIDATE":
            res = self.complete_barcode_validate(picking.id)
            self._barcode_record_scan(code, "command", res["message"], picking=picking)
            return res
        if upper == "O-CMD.PACK":
            res = self.complete_barcode_put_in_pack(picking.id)
            self._barcode_record_scan(code, "command", res["message"], picking=picking)
            return res

        if picking.state in ("done", "cancel"):
            msg = self.env._("Transfer %s is already %s.", picking.name, picking.state)
            self._barcode_record_scan(code, "unknown", msg, picking=picking)
            return {
                "status": "warning",
                "matched_kind": "unknown",
                "message": msg,
                "picking": self.complete_barcode_get_picking_state(picking.id),
            }

        active_loc = (
            self.env["stock.location"].browse(int(active_location_id)).exists()
            if active_location_id
            else self.env["stock.location"]
        )

        # 2. Location barcode
        location = self.env["stock.location"].search([("barcode", "=", code)], limit=1)
        if location:
            msg = self.env._("Active location set to %s.", location.complete_name)
            self._barcode_record_scan(code, "location", msg, picking=picking, location=location)
            return {
                "status": "info",
                "matched_kind": "location",
                "active_location_id": location.id,
                "active_location_name": location.complete_name,
                "message": msg,
                "picking": self.complete_barcode_get_picking_state(picking.id),
            }

        # 3. Package barcode (stock.package in Odoo 20)
        if "stock.package" in self.env:
            package = self.env["stock.package"].search([("name", "=", code)], limit=1)
            if package:
                unpacked = picking.move_line_ids.filtered(
                    lambda ml: ml.picked and not ml.result_package_id
                )
                if unpacked:
                    unpacked.write({"result_package_id": package.id})
                msg = self.env._("Package %s assigned.", package.name)
                self._barcode_record_scan(code, "package", msg, picking=picking)
                return {
                    "status": "success",
                    "matched_kind": "package",
                    "message": msg,
                    "picking": self.complete_barcode_get_picking_state(picking.id),
                }

        # 4. Product barcode (main barcode, multi-barcode, or SKU)
        product = self._barcode_find_product(code)
        if product:
            picking._barcode_increment_product(product, qty=1.0, active_location=active_loc)
            msg = self.env._("Scanned +1 %s.", product.display_name)
            self._barcode_record_scan(
                code,
                "product",
                msg,
                picking=picking,
                product=product,
                location=active_loc or None,
                quantity_delta=1.0,
            )
            return {
                "status": "success",
                "matched_kind": "product",
                "message": msg,
                "picking": self.complete_barcode_get_picking_state(picking.id),
            }

        # 5. Lot / Serial Number barcode
        lot = self.env["stock.lot"].search(
            [("name", "=", code), ("company_id", "in", [picking.company_id.id, False])],
            limit=1,
        )
        if lot:
            picking._barcode_increment_product(
                lot.product_id, qty=1.0, lot=lot, active_location=active_loc
            )
            msg = self.env._("Scanned lot %s (%s).", lot.name, lot.product_id.display_name)
            self._barcode_record_scan(
                code,
                "lot",
                msg,
                picking=picking,
                product=lot.product_id,
                location=active_loc or None,
                quantity_delta=1.0,
            )
            return {
                "status": "success",
                "matched_kind": "lot",
                "message": msg,
                "picking": self.complete_barcode_get_picking_state(picking.id),
            }

        msg = self.env._("No product, lot, location, or package matches barcode '%s'.", code)
        self._barcode_record_scan(code, "unknown", msg, picking=picking)
        return {
            "status": "warning",
            "matched_kind": "unknown",
            "message": msg,
            "picking": self.complete_barcode_get_picking_state(picking.id),
        }

    @api.model
    def complete_barcode_adjust_line(
        self, picking_id, move_line_id=False, move_id=False, delta_qty=1.0, lot_name=False
    ):
        """Manually adjust quantity or assign a lot/serial from the touch UI."""
        picking = self.browse(int(picking_id)).exists()
        if not picking:
            raise UserError(self.env._("Transfer not found."))
        picking.check_access("write")
        if picking.state in ("done", "cancel"):
            raise UserError(self.env._("Cannot modify a completed or cancelled transfer."))

        ml = (
            self.env["stock.move.line"].browse(int(move_line_id)).exists()
            if move_line_id
            else self.env["stock.move.line"]
        )
        if not ml and move_id:
            move = self.env["stock.move"].browse(int(move_id)).exists()
            if move:
                ml = self.env["stock.move.line"].create({
                    "picking_id": picking.id,
                    "move_id": move.id,
                    "product_id": move.product_id.id,
                    "uom_id": move.uom_id.id,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "quantity": max(0.0, float(delta_qty)),
                    "picked": True,
                    "company_id": picking.company_id.id,
                })
        elif ml:
            new_qty = max(0.0, float(ml.quantity or 0.0) + float(delta_qty))
            vals = {"quantity": new_qty, "picked": new_qty > 0.0}
            if lot_name is not False:
                vals["lot_name"] = lot_name or False
            ml.write(vals)

        return {
            "status": "success",
            "message": self.env._("Line updated."),
            "picking": self.complete_barcode_get_picking_state(picking.id),
        }

    @api.model
    def complete_barcode_put_in_pack(self, picking_id):
        picking = self.browse(int(picking_id)).exists()
        if not picking:
            raise UserError(self.env._("Transfer not found."))
        picking.check_access("write")
        package = picking.action_put_in_pack()
        pkg_name = package.name if hasattr(package, "name") and package else ""
        return {
            "status": "success",
            "matched_kind": "command",
            "message": self.env._("Packed items%s.", f" into {pkg_name}" if pkg_name else ""),
            "picking": self.complete_barcode_get_picking_state(picking.id),
        }

    @api.model
    def complete_barcode_validate(self, picking_id):
        picking = self.browse(int(picking_id)).exists()
        if not picking:
            raise UserError(self.env._("Transfer not found."))
        picking.check_access("write")
        res = picking.with_context(skip_backorder=True).button_validate()
        if isinstance(res, dict) and res.get("res_model") == "stock.backorder.confirmation":
            wiz = self.env["stock.backorder.confirmation"].with_context(
                res.get("context", {})
            ).create({})
            wiz.process()
        return {
            "status": "success",
            "matched_kind": "command",
            "message": self.env._("Transfer %s validated.", picking.name),
            "picking": self.complete_barcode_get_picking_state(picking.id),
        }
