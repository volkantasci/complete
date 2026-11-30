# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import UserError


class StockQuant(models.Model):
    _inherit = "stock.quant"

    @api.model
    def complete_barcode_inventory_state(self, location_id=False):
        """Return internal stock locations and countable quants for Inventory Count mode."""
        self.check_access("read")
        company = self.env.company
        locations = self.env["stock.location"].search(
            [("usage", "=", "internal"), ("company_id", "in", [company.id, False])],
            order="complete_name",
            limit=50,
        )
        loc = (
            self.env["stock.location"].browse(int(location_id)).exists()
            if location_id
            else locations[:1]
        )
        domain = [("company_id", "=", company.id)]
        if loc:
            domain.append(("location_id", "=", loc.id))
        quants = self.search(domain, order="product_id, id", limit=100)
        return {
            "active_location_id": loc.id if loc else False,
            "active_location_name": loc.complete_name if loc else "",
            "locations": [
                {"id": loc_rec.id, "name": loc_rec.complete_name, "barcode": loc_rec.barcode or ""}
                for loc_rec in locations
            ],
            "quants": [
                {
                    "id": q.id,
                    "product_id": q.product_id.id,
                    "product_name": q.product_id.display_name,
                    "barcode": q.product_id.barcode or "",
                    "location_id": q.location_id.id,
                    "location_name": q.location_id.complete_name,
                    "lot_name": q.lot_id.name if q.lot_id else "",
                    "on_hand": float(q.quantity or 0.0),
                    "counted": float(q.inventory_quantity or 0.0),
                    "inventory_quantity_set": bool(q.inventory_quantity_set),
                    "diff": float(q.inventory_diff_quantity or 0.0),
                }
                for q in quants
            ],
        }

    @api.model
    def complete_barcode_inventory_scan(self, barcode, location_id=False, qty_delta=1.0):
        """Scan a location or product barcode during Inventory Count mode."""
        self.check_access("write")
        code = (barcode or "").strip()
        if not code:
            raise UserError(self.env._("Scan a location or product barcode."))

        location = self.env["stock.location"].search(
            [("barcode", "=", code), ("usage", "=", "internal")], limit=1
        )
        if location:
            msg = self.env._("Count location switched to %s.", location.complete_name)
            self.env["stock.picking"]._barcode_record_scan(
                code, "location", msg, location=location
            )
            return {
                "status": "info",
                "message": msg,
                "inventory": self.complete_barcode_inventory_state(location.id),
            }

        active_loc = (
            self.env["stock.location"].browse(int(location_id)).exists()
            if location_id
            else self.env["stock.location"].search(
                [("usage", "=", "internal"), ("company_id", "in", [self.env.company.id, False])],
                limit=1,
            )
        )
        if not active_loc:
            raise UserError(self.env._("No internal stock location found for inventory count."))

        product = self.env["stock.picking"]._barcode_find_product(code)
        if not product:
            msg = self.env._("No product or internal location matches barcode '%s'.", code)
            self.env["stock.picking"]._barcode_record_scan(code, "unknown", msg)
            return {
                "status": "warning",
                "message": msg,
                "inventory": self.complete_barcode_inventory_state(active_loc.id),
            }

        quant = self.search(
            [
                ("product_id", "=", product.id),
                ("location_id", "=", active_loc.id),
                ("lot_id", "=", False),
                ("package_id", "=", False),
            ],
            limit=1,
        )
        if not quant:
            quant = self.create({
                "product_id": product.id,
                "location_id": active_loc.id,
                "inventory_quantity": float(qty_delta),
            })
        else:
            base = quant.inventory_quantity if quant.inventory_quantity_set else 0.0
            quant.inventory_quantity = max(0.0, float(base) + float(qty_delta))

        msg = self.env._(
            "Counted %s at %s (total: %g).",
            product.display_name,
            active_loc.complete_name,
            quant.inventory_quantity,
        )
        self.env["stock.picking"]._barcode_record_scan(
            code,
            "inventory",
            msg,
            product=product,
            location=active_loc,
            quantity_delta=float(qty_delta),
        )
        return {
            "status": "success",
            "message": msg,
            "inventory": self.complete_barcode_inventory_state(active_loc.id),
        }

    @api.model
    def complete_barcode_inventory_apply(self, location_id=False, quant_ids=None):
        """Apply all counted inventory quantities in the active location."""
        self.check_access("write")
        domain = [("inventory_quantity_set", "=", True)]
        if quant_ids:
            domain.append(("id", "in", [int(qid) for qid in quant_ids]))
        elif location_id:
            domain.append(("location_id", "=", int(location_id)))
        targets = self.search(domain)
        if not targets:
            raise UserError(self.env._("No counted inventory lines to apply."))
        targets.action_apply_inventory()
        return {
            "status": "success",
            "message": self.env._("Applied inventory count for %d lines.", len(targets)),
            "inventory": self.complete_barcode_inventory_state(location_id),
        }
