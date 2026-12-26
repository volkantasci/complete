# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StockQuantBarcode(models.Model):
    _inherit = "stock.quant"

    dummy_id = fields.Char(string="Client Reference", store=False)
    has_count_requested = fields.Boolean(
        string="Count Requested",
        default=False,
        copy=False,
    )
    image_1920 = fields.Image(related="product_id.image_1920", readonly=True)
    product_reference_code = fields.Char(related="product_id.default_code", readonly=True)

    @api.model
    def _get_inventory_user_groups(self):
        """Barcode users count inventory and can be assigned counts like Inventory users."""
        groups = super()._get_inventory_user_groups()
        return groups | self.env.ref("stock_barcode.group_barcode_user")

    @api.model
    def _cb_due_inventory_domain(self):
        today = fields.Date.context_today(self)
        return [
            ("location_id.usage", "in", ("internal", "transit")),
            ("company_id", "in", self.env.companies.ids),
            ("inventory_date", "<=", today),
            "|",
            ("user_id", "=", self.env.uid),
            ("user_id", "=", False),
        ]

    @api.model
    def _cb_due_uncounted_count(self):
        dom = self._cb_due_inventory_domain() + [("inventory_quantity_set", "=", False)]
        return self.search_count(dom)

    def _cb_serialize_single_quant(self, q):
        prod = q.product_id
        return {
            "id": q.id,
            "product_id": prod.id,
            "product_name": prod.name,
            "product_code": prod.default_code or "",
            "product_barcode": prod.barcode or "",
            "formatted_product_barcode": (
                f"[{prod.barcode}]" if prod.barcode else _("No Barcode")
            ),
            "product_tracking": prod.tracking if prod.tracking in ("lot", "serial") else "none",
            "has_image": bool(prod.image_128),
            "image_url": (
                f"/web/image/product.product/{prod.id}/image_128" if prod.image_128 else ""
            ),
            "image_full_url": (
                f"/web/image/product.product/{prod.id}/image_1920" if prod.image_128 else ""
            ),
            "uom_id": q.uom_id.id,
            "uom_name": q.uom_id.name,
            "location_id": q.location_id.id,
            "location_name": q.location_id.complete_name,
            "location_barcode": q.location_id.barcode or "",
            "lot_id": q.lot_id.id or False,
            "lot_name": q.lot_id.name if q.lot_id else "",
            "package_id": q.package_id.id or False,
            "package_name": q.package_id.name if q.package_id else "",
            "owner_id": q.owner_id.id or False,
            "owner_name": q.owner_id.display_name if q.owner_id else "",
            "expected_qty": round(q.quantity, 4),
            "counted_qty": round(q.inventory_quantity, 4) if q.inventory_quantity_set else None,
            "inventory_quantity_set": bool(q.inventory_quantity_set),
            "has_count_requested": bool(q.has_count_requested),
        }

    def _cb_serialize_quants(self):
        return [
            self._cb_serialize_single_quant(q)
            for q in self.sorted(
                key=lambda x: (
                    x.location_id.complete_name or "",
                    x.product_id.default_code or "",
                    x.id,
                )
            )
        ]

    @api.model
    def get_stock_barcode_data_records(self, extra_quant_ids=None):
        dom = self._cb_due_inventory_domain()
        quants = self.search(dom, limit=300)
        if extra_quant_ids:
            quants |= self.browse(extra_quant_ids).exists()
        return quants._cb_serialize_quants()

    @api.model
    def _get_stock_barcode_data(self, extra_quant_ids=None):
        user = self.env.user
        icp = self.env["ir.config_parameter"].sudo()
        groups = {
            "group_stock_multi_locations": user.has_group("stock.group_stock_multi_locations"),
            "group_tracking_lot": user.has_group("stock.group_tracking_lot"),
            "group_production_lot": user.has_group("stock.group_production_lot"),
            "group_uom": user.has_group("uom.group_uom"),
            "group_tracking_owner": user.has_group("stock.group_tracking_owner"),
        }
        show_expected = icp.get_bool("stock.show_expected_quantity_count", True)
        locations = self.env["stock.location"].search([
            ("usage", "in", ("internal", "transit")),
            ("company_id", "in", [False] + self.env.companies.ids),
        ])
        uoms = self.env["uom.uom"].search([], limit=200)
        packages = self.env["stock.package"].search(
            [("company_id", "in", [False] + self.env.companies.ids)], limit=200
        )
        owners = (
            self.env["res.partner"].search([("active", "=", True)], limit=100)
            if groups["group_tracking_owner"]
            else self.env["res.partner"].browse()
        )
        lines = self.get_stock_barcode_data_records(extra_quant_ids=extra_quant_ids)
        return {
            "data": {
                "model": "stock.quant",
                "res_id": False,
                "show_quantity_count": show_expected,
                "user_id": user.id,
                "config": {
                    "barcode_separator_regex": icp.get_str(
                        "stock_barcode.barcode_separator_regex", "[;,]"
                    ),
                    "mute_sound": icp.get_bool("stock_barcode.mute_sound_notifications", False),
                    "delay_between_scan": (
                        icp.get_int("stock_barcode.delay_between_scan", 2000) or 2000
                    ),
                },
                "lines": lines,
                "locations": [
                    {
                        "id": loc.id,
                        "name": loc.complete_name,
                        "barcode": loc.barcode or "",
                        "usage": loc.usage,
                    }
                    for loc in locations
                ],
                "uoms": [{"id": u.id, "name": u.name, "factor": u.factor} for u in uoms],
                "packages": [{"id": p.id, "name": p.name} for p in packages],
                "owners": [{"id": o.id, "name": o.display_name} for o in owners],
            },
            "groups": groups,
        }

    @api.model
    def barcode_write(self, vals):
        """Persist batched or single quant updates from Physical Inventory scanner."""
        items = vals if isinstance(vals, list) else [vals]
        touched_ids = []
        today = fields.Date.context_today(self)
        for item in items:
            qid = item.get("id")
            lot_id = item.get("lot_id") or False
            lot_name = (item.get("lot_name") or "").strip()
            prod_id = item.get("product_id")
            if lot_name and not lot_id and prod_id:
                existing_lot = self.env["stock.lot"].search(
                    [
                        ("name", "=", lot_name),
                        ("product_id", "=", int(prod_id)),
                        ("company_id", "in", [False, self.env.company.id]),
                    ],
                    limit=1,
                )
                if existing_lot:
                    lot_id = existing_lot.id
                else:
                    lot_id = self.env["stock.lot"].create({
                        "name": lot_name,
                        "product_id": int(prod_id),
                        "company_id": self.env.company.id,
                    }).id

            if qid:
                q = self.browse(int(qid)).exists()
                if not q:
                    continue
                is_set = bool(item.get("inventory_quantity_set", True))
                qty_val = float(item.get("inventory_quantity", 0.0)) if is_set else 0.0
                wvals = {
                    "inventory_quantity_set": is_set,
                    "inventory_quantity": qty_val,
                    "user_id": self.env.uid,
                    "inventory_date": today,
                }
                q.write(wvals)
                touched_ids.append(q.id)
            else:
                if not prod_id:
                    continue
                prod = self.env["product.product"].browse(int(prod_id))
                if not prod.is_storable:
                    raise UserError(
                        _("Only storable products can be counted in Physical Inventory.")
                    )
                loc_id = item.get("location_id")
                if not loc_id:
                    wh = self.env["stock.warehouse"].search(
                        [("company_id", "=", self.env.company.id)], limit=1
                    )
                    loc_id = wh.lot_stock_id.id
                existing = self.search(
                    [
                        ("product_id", "=", prod.id),
                        ("location_id", "=", int(loc_id)),
                        ("lot_id", "=", lot_id or False),
                        ("package_id", "=", item.get("package_id") or False),
                        ("owner_id", "=", item.get("owner_id") or False),
                    ],
                    limit=1,
                )
                is_set = bool(item.get("inventory_quantity_set", True))
                qty_val = float(item.get("inventory_quantity", 0.0)) if is_set else 0.0
                if existing:
                    existing.write({
                        "inventory_quantity": qty_val,
                        "inventory_quantity_set": is_set,
                        "inventory_date": today,
                        "user_id": self.env.uid,
                    })
                    touched_ids.append(existing.id)
                else:
                    created = self.with_context(inventory_mode=True).create({
                        "product_id": prod.id,
                        "location_id": int(loc_id),
                        "lot_id": lot_id or False,
                        "package_id": item.get("package_id") or False,
                        "owner_id": item.get("owner_id") or False,
                        "inventory_quantity": qty_val,
                        "inventory_quantity_set": is_set,
                        "inventory_date": today,
                        "user_id": self.env.uid,
                    })
                    touched_ids.append(created.id)
        return self._get_stock_barcode_data(extra_quant_ids=touched_ids)

    def action_remove_quant_in_barcode(self):
        """Remove an unrequested zero-counted quant from the active barcode session."""
        for q in self:
            if not q.has_count_requested:
                q.write({
                    "inventory_quantity": 0.0,
                    "inventory_quantity_set": False,
                    "inventory_date": False,
                })
        return True

    def action_validate(self, inventory_name=None, zero_uncounted_siblings=False):
        """Apply set quants with optional reason and sibling-serial zeroing."""
        quants = self.filtered("inventory_quantity_set")
        if not quants:
            raise UserError(_("There are no counted lines to apply."))
        if zero_uncounted_siblings:
            # Find uncounted tracked sibling quants in the same product+location pairs
            for prod_id, loc_id in set((q.product_id.id, q.location_id.id) for q in quants):
                if self.env["product.product"].browse(prod_id).tracking in ("lot", "serial"):
                    siblings = self.env["stock.quant"].search([
                        ("product_id", "=", prod_id),
                        ("location_id", "=", loc_id),
                        ("inventory_quantity_set", "=", False),
                        ("quantity", ">", 0.0),
                    ])
                    if siblings:
                        siblings.write({
                            "inventory_quantity": 0.0,
                            "inventory_quantity_set": True,
                        })
                        quants |= siblings
        ctx = dict(self.env.context)
        if inventory_name:
            ctx["inventory_name"] = inventory_name
        quants.with_context(ctx).action_apply_inventory()
        return {"status": "applied", "applied_count": len(quants)}

    @api.model
    def cb_check_uncounted_siblings(self, quant_ids):
        """Detect uncounted tracked sibling quants for counted product+location groups."""
        quants = self.browse(quant_ids).filtered("inventory_quantity_set")
        uncounted = self.browse()
        for prod_id, loc_id in set((q.product_id.id, q.location_id.id) for q in quants):
            prod = self.env["product.product"].browse(prod_id)
            if prod.tracking in ("lot", "serial"):
                uncounted |= self.search([
                    ("product_id", "=", prod_id),
                    ("location_id", "=", loc_id),
                    ("inventory_quantity_set", "=", False),
                    ("quantity", ">", 0.0),
                ])
        return [
            {
                "id": q.id,
                "product_name": q.product_id.display_name,
                "location_name": q.location_id.complete_name,
                "lot_name": q.lot_id.name if q.lot_id else "",
                "quantity": q.quantity,
            }
            for q in uncounted
        ]

    # ------------------------------------------------------------------
    # Backwards-compatible inventory helpers (Sprint 3 API tests)
    # ------------------------------------------------------------------

    @api.model
    def complete_barcode_inventory_scan(self, barcode, location_id=False, qty=1.0):
        code = (barcode or "").strip()
        loc = self.env["stock.location"].search([("barcode", "=", code)], limit=1)
        if loc:
            return {
                "status": "success",
                "matched_kind": "location",
                "inventory": {"active_location_id": loc.id, "location_name": loc.complete_name},
            }
        prod = self.env["product.product"]._cb_find_by_barcode(code)
        if not prod:
            return {"status": "warning", "matched_kind": "unknown"}
        if not prod.is_storable:
            return {"status": "warning", "matched_kind": "non_storable"}
        if not location_id:
            wh = self.env["stock.warehouse"].search(
                [("company_id", "=", self.env.company.id)], limit=1
            )
            location_id = wh.lot_stock_id.id
        existing = self.search(
            [("product_id", "=", prod.id), ("location_id", "=", int(location_id))], limit=1
        )
        base = (
            existing.inventory_quantity
            if (existing and existing.inventory_quantity_set)
            else 0.0
        )
        self.barcode_write({
            "id": existing.id if existing else False,
            "product_id": prod.id,
            "location_id": int(location_id),
            "inventory_quantity": base + float(qty or 1.0),
            "inventory_quantity_set": True,
        })
        return {
            "status": "success",
            "matched_kind": "product",
            "inventory": {"active_location_id": int(location_id)},
        }

    @api.model
    def complete_barcode_inventory_apply(self, location_id=False):
        dom = [("inventory_quantity_set", "=", True)]
        if location_id:
            dom.append(("location_id", "=", int(location_id)))
        quants = self.search(dom)
        if quants:
            quants.action_validate()
        return {"status": "success", "applied_count": len(quants)}
