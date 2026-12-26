# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

# Operational command barcodes (both spec short codes and legacy Complete codes)
COMMAND_MAP = {
    "OCDMENU": "main_menu",
    "OBTVALI": "validate",
    "OBTPACK": "put_in_pack",
    "OCDCANC": "cancel",
    "OBTSCRA": "scrap",
    "OBTRETU": "return_picking",
    "OBTPRSL": "print_delivery_slip",
    "OBTPROP": "print_picking_operations",
    "OBTAPPLY": "inventory_apply",
    "OBTWREV": "inventory_wait_review",
    "OBTUPCK": "unpack",
    "O-CMD.VALIDATE": "validate",
    "O-CMD.PACK": "put_in_pack",
    "O-CMD.MAIN-MENU": "main_menu",
    "O-CMD.CANCEL": "cancel",
    "O-CMD.SCRAP": "scrap",
}


class StockPickingBarcode(models.Model):
    _inherit = "stock.picking"
    _barcode_field = "name"

    display_batch_button = fields.Boolean(
        compute="_compute_cb_display_batch_button",
    )

    @api.depends("batch_id", "batch_id.state")
    def _compute_cb_display_batch_button(self):
        for picking in self:
            picking.display_batch_button = bool(
                picking.batch_id and picking.batch_id.state == "in_progress"
            )

    # ------------------------------------------------------------------
    # Navigation & window actions
    # ------------------------------------------------------------------

    def action_open_picking_client_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "stock_barcode_client_action",
            "target": "fullscreen",
            "params": {
                "model": "stock.picking",
                "res_id": self.id,
                "active_id": self.id,
            },
        }

    def action_open_barcode_scanner(self):
        return self.action_open_picking_client_action()

    @api.model
    def action_open_new_picking(self, picking_type_id=None):
        ptype_id = picking_type_id or self.env.context.get("default_picking_type_id")
        ptype = (
            self.env["stock.picking.type"].browse(ptype_id)
            if ptype_id
            else self.env["stock.picking.type"].search(
                [("company_id", "in", self.env.companies.ids)], limit=1
            )
        )
        if not ptype or not ptype.exists():
            raise UserError(_("No warehouse operation type is available."))
        picking = self.create({
            "picking_type_id": ptype.id,
            "location_id": ptype.default_location_src_id.id,
            "location_dest_id": ptype.default_location_dest_id.id,
            "user_id": self.env.uid,
        })
        return picking.action_open_picking_client_action()

    def action_cancel_from_barcode(self):
        self.ensure_one()
        wiz = self.env["stock_barcode.cancel.operation"].create({"picking_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": _("Cancel Transfer"),
            "res_model": "stock_barcode.cancel.operation",
            "res_id": wiz.id,
            "views": [[False, "form"]],
            "view_mode": "form",
            "target": "new",
        }

    def action_create_return_picking(self):
        self.ensure_one()
        if self.state != "done":
            raise UserError(_("Only completed transfers can be returned."))
        ret = self._create_return()
        if ret.state == "draft":
            ret.action_confirm()
        if ret.state in ("confirmed", "waiting"):
            ret.action_assign()
        return ret.action_open_picking_client_action()

    @api.model
    def filter_on_barcode(self, barcode, picking_type_id=None):
        """Filter ready/pending transfers of an operation type by scanned barcode."""
        code = (barcode or "").strip()
        if not code:
            return {"warning": {"message": _("Scan a valid barcode to filter transfers.")}}
        base_dom = [("state", "in", ("assigned", "confirmed", "waiting", "draft"))]
        if picking_type_id:
            base_dom.append(("picking_type_id", "=", int(picking_type_id)))
        matched_ids = []
        # 1. Product / packaging UoM
        product = self.env["product.product"]._cb_find_by_barcode(code)
        if product:
            matched = self.search(base_dom + [("move_ids.product_id", "=", product.id)])
            matched_ids = matched.ids
        # 2. Package
        if not matched_ids and self.env.user.has_group("stock.group_tracking_lot"):
            pkg = self.env["stock.package"].search([("name", "=", code)], limit=1)
            if pkg:
                matched = self.search(
                    base_dom
                    + [
                        "|",
                        ("move_line_ids.package_id", "=", pkg.id),
                        ("move_line_ids.result_package_id", "=", pkg.id),
                    ]
                )
                matched_ids = matched.ids
        # 3. Lot/Serial
        if not matched_ids and self.env.user.has_group("stock.group_production_lot"):
            lots = self.env["stock.lot"].search([("name", "=", code)])
            if lots:
                matched = self.search(base_dom + [("move_line_ids.lot_id", "in", lots.ids)])
                matched_ids = matched.ids
        # 4. Transfer reference
        if not matched_ids:
            matched = self.search(base_dom + [("name", "=", code)])
            matched_ids = matched.ids

        if matched_ids:
            return {"picking_ids": matched_ids, "count": len(matched_ids)}

        hints = [_("transfer"), _("product")]
        if self.env.user.has_group("stock.group_production_lot"):
            hints.append(_("lot"))
        if self.env.user.has_group("uom.group_uom"):
            hints.append(_("packaging"))
        if self.env.user.has_group("stock.group_tracking_lot"):
            hints.append(_("package"))
        return {
            "warning": {
                "title": _("No matching transfer"),
                "message": _(
                    "No open transfer matched '%(code)s'. Try scanning a %(kinds)s barcode.",
                    code=code,
                    kinds=", ".join(hints),
                ),
            }
        }

    # ------------------------------------------------------------------
    # Full Barcode Data Payload (_get_stock_barcode_data)
    # ------------------------------------------------------------------

    def _cb_get_groups(self):
        user = self.env.user
        return {
            "group_stock_multi_locations": user.has_group("stock.group_stock_multi_locations"),
            "group_tracking_lot": user.has_group("stock.group_tracking_lot"),
            "group_production_lot": user.has_group("stock.group_production_lot"),
            "group_uom": user.has_group("uom.group_uom"),
            "group_tracking_owner": user.has_group("stock.group_tracking_owner"),
            "group_stock_sign_delivery": user.has_group("stock.group_stock_sign_delivery"),
            "group_stock_picking_batch": user.has_group("stock.group_stock_picking_batch"),
            "group_user_regular": user.has_group("base.group_user"),
        }

    def _cb_get_print_actions(self):
        self.ensure_one()
        actions = [
            {
                "key": "picking",
                "label": _("Print Picking Operations"),
                "report": "stock.action_report_picking",
                "builtin": True,
            },
            {
                "key": "delivery",
                "label": _("Print Delivery Slip"),
                "report": "stock.action_report_delivery",
                "builtin": True,
            },
            {
                "key": "labels",
                "label": _("Print Labels"),
                "method": "action_open_label_type",
                "builtin": True,
            },
        ]
        if self.env.user.has_group("stock.group_tracking_lot"):
            actions.append({
                "key": "packages",
                "label": _("Print Packages"),
                "report": "stock.action_report_picking_packages",
                "builtin": True,
            })
        return actions

    def _cb_serialize_picking(self):
        self.ensure_one()
        ptype = self.picking_type_id
        note_text = html2plaintext(self.note or "").strip() if self.note else ""
        warning_text = ""
        if self.partner_id and getattr(self.partner_id, "picking_warn_msg", False):
            warning_text = self.partner_id.picking_warn_msg
        return {
            "id": self.id,
            "name": self.name,
            "origin": self.origin or "",
            "state": self.state,
            "company_id": self.company_id.id,
            "scheduled_date": fields.Datetime.to_string(self.scheduled_date)
            if self.scheduled_date
            else False,
            "partner_id": self.partner_id.id or False,
            "partner_name": self.partner_id.display_name if self.partner_id else "",
            "note": note_text,
            "picking_warning": warning_text,
            "location_id": self.location_id.id,
            "location_name": self.location_id.complete_name,
            "location_dest_id": self.location_dest_id.id,
            "location_dest_name": self.location_dest_id.complete_name,
            "picking_type_id": ptype.id,
            "picking_type_name": ptype.name,
            "picking_type_code": ptype.code,
            "create_backorder": ptype.create_backorder,
            "use_create_lots": bool(ptype.use_create_lots),
            "use_existing_lots": bool(ptype.use_existing_lots),
            "has_signature": bool(self.signature) if "signature" in self._fields else False,
            "show_allocation": bool(
                ptype.code in ("incoming", "internal")
                and getattr(self, "show_allocation", False)
            ),
            "print_actions": self._cb_get_print_actions(),
            "can_scrap": bool(
                (ptype.code != "incoming" or self.state == "done")
                and self.state != "cancel"
            ),
            "scrap_context": self._cb_get_scrap_context(),
            "candidate_pickings": [
                {"id": picking.id, "name": picking.name}
                for picking in self._cb_get_candidate_pickings()
            ],
            "batchable_product_ids": self._cb_batchable_product_ids(
                self._cb_get_candidate_pickings()
            ),
        }

    def _cb_serialize_move_line(self, ml, demand):
        ptype = self.picking_type_id
        move = ml.move_id
        prod = ml.product_id
        tracking_mode = prod.tracking if prod.tracking in ("lot", "serial") else "none"
        show_lot = bool(ml.picked or ptype.show_reserved_sns)
        visible_lot_id = (ml.lot_id.id or False) if show_lot else False
        visible_lot_name = (
            (ml.lot_id.name if ml.lot_id else (ml.lot_name or "")) if show_lot else ""
        )
        return {
            "id": ml.id,
            "picking_id": self.id,
            "move_id": move.id if move else False,
            "product_id": prod.id,
            "product_name": prod.name,
            "product_code": prod.default_code or "",
            "product_barcode": prod.barcode or "",
            "formatted_product_barcode": ml.formatted_product_barcode,
            "product_tracking": tracking_mode,
            "has_image": bool(prod.image_128),
            "image_url": (
                f"/web/image/product.product/{prod.id}/image_128" if prod.image_128 else ""
            ),
            "image_full_url": (
                f"/web/image/product.product/{prod.id}/image_1920" if prod.image_128 else ""
            ),
            "uom_id": ml.uom_id.id,
            "uom_name": ml.uom_id.name,
            "packaging_uom_name": (
                ml.packaging_uom_id.name
                if ml.packaging_uom_id and ml.packaging_uom_id != ml.uom_id
                else ""
            ),
            "packaging_uom_qty": ml.packaging_uom_qty if ml.packaging_uom_id else 0.0,
            "demand": round(demand, 4),
            "qty_done": round(ml.quantity if ml.picked else 0.0, 4),
            "picked": bool(ml.picked),
            "state": ml.state,
            "location_id": ml.location_id.id,
            "location_name": ml.location_id.complete_name,
            "location_barcode": ml.location_id.barcode or "",
            "location_dest_id": ml.location_dest_id.id,
            "location_dest_name": ml.location_dest_id.complete_name,
            "location_dest_barcode": ml.location_dest_id.barcode or "",
            "location_processed": bool(ml.location_processed),
            "lot_id": visible_lot_id,
            "lot_name": visible_lot_name,
            "hide_lot": bool(ml.hide_lot),
            "hide_lot_name": bool(ml.hide_lot_name),
            "package_id": ml.package_id.id or False,
            "package_name": ml.package_id.name if ml.package_id else "",
            "result_package_id": ml.result_package_id.id or False,
            "result_package_name": ml.result_package_id.name if ml.result_package_id else "",
            "outermost_result_package_id": ml.outermost_result_package_id.id or False,
            "outermost_result_package_name": (
                ml.outermost_result_package_id.name if ml.outermost_result_package_id else ""
            ),
            "owner_id": ml.owner_id.id or False,
            "owner_name": ml.owner_id.name if ml.owner_id else "",
            "description_picking": (
                move.description_picking
                if move
                and move.description_picking
                and move.description_picking.strip() != prod.name
                and move.description_picking.strip() != prod.display_name
                else ""
            ),
            "is_reserved": bool(move and move.product_uom_qty > 0),
            "can_delete": bool(not move or not move.product_uom_qty or not ml.picked),
        }

    def _cb_serialize_unreserved_move(self, move):
        prod = move.product_id
        tracking_mode = prod.tracking if prod.tracking in ("lot", "serial") else "none"
        return {
            "id": f"move_{move.id}",
            "picking_id": self.id,
            "move_id": move.id,
            "product_id": prod.id,
            "product_name": prod.name,
            "product_code": prod.default_code or "",
            "product_barcode": prod.barcode or "",
            "formatted_product_barcode": (
                f"[{prod.barcode}]" if prod.barcode else _("No Barcode")
            ),
            "product_tracking": tracking_mode,
            "has_image": bool(prod.image_128),
            "image_url": (
                f"/web/image/product.product/{prod.id}/image_128" if prod.image_128 else ""
            ),
            "image_full_url": (
                f"/web/image/product.product/{prod.id}/image_1920" if prod.image_128 else ""
            ),
            "uom_id": move.uom_id.id,
            "uom_name": move.uom_id.name,
            "packaging_uom_name": "",
            "packaging_uom_qty": 0.0,
            "demand": round(move.product_uom_qty, 4),
            "qty_done": 0.0,
            "picked": False,
            "state": move.state,
            "location_id": move.location_id.id,
            "location_name": move.location_id.complete_name,
            "location_barcode": move.location_id.barcode or "",
            "location_dest_id": move.location_dest_id.id,
            "location_dest_name": move.location_dest_id.complete_name,
            "location_dest_barcode": move.location_dest_id.barcode or "",
            "location_processed": False,
            "lot_id": False,
            "lot_name": "",
            "hide_lot": False,
            "hide_lot_name": False,
            "package_id": False,
            "package_name": "",
            "result_package_id": False,
            "result_package_name": "",
            "outermost_result_package_id": False,
            "outermost_result_package_name": "",
            "owner_id": False,
            "owner_name": "",
            "description_picking": "",
            "is_reserved": True,
            "can_delete": False,
        }

    def _cb_extend_barcode_payload(self, payload):
        return payload

    def _cb_get_tracked_packages(self):
        """Packages shown to the barcode client: usable packages plus, with package
        tracking enabled, the source packages, destination packages, their containers and
        the destination packages of destination packages of this transfer's lines."""
        Package = self.env["stock.package"]
        companies = [False, *self.env.companies.ids]
        packages = Package.search([("company_id", "in", companies)], limit=200)
        if not self.env.user.has_group("stock.group_tracking_lot"):
            return packages
        move_lines = self.move_line_ids
        source_packages = move_lines.package_id
        result_packages = move_lines.result_package_id
        tracked = source_packages | result_packages
        if not tracked:
            return packages
        tracked |= tracked.filtered("parent_package_id").parent_package_id
        tracked |= tracked.parent_package_id
        tracked |= tracked.filtered("package_dest_id").package_dest_id
        tracked = tracked.exists().filtered(lambda p: p.company_id.id in companies)
        return packages | tracked

    def _cb_get_candidate_pickings(self):
        """Waiting receipts of the same partner side (and same operation type) that may be
        batched with this receipt when a scanned product is not expected on it."""
        self.ensure_one()
        domain = [
            ("id", "!=", self.id),
            ("state", "in", ("assigned", "confirmed", "waiting")),
            ("picking_type_id", "=", self.picking_type_id.id),
            ("company_id", "=", self.company_id.id),
        ]
        if self.partner_id:
            domain.append(("partner_id", "child_of", self.partner_id.commercial_partner_id.id))
        else:
            domain.append(("partner_id", "=", False))
        return self.search(domain)

    def _cb_batchable_product_ids(self, candidate_pickings):
        """Products waiting (unpicked move lines) on the given candidate pickings."""
        return candidate_pickings.mapped(
            lambda p: p.move_line_ids.filtered(lambda ml: not ml.picked).product_id
        ).ids

    def _cb_get_scrap_context(self):
        """Context defaults for the barcode scrap form: the destination location once the
        transfer is done, otherwise its source location."""
        self.ensure_one()
        source_location = self.location_dest_id if self.state == "done" else self.location_id
        return {
            "default_location_id": source_location.id,
            "default_location_dest_id": self.company_id.scrap_location_id.id,
            "default_quantity": 1.0,
            "default_is_scrap": True,
        }

    def action_batch_pickings_from_barcode(self, product_id=None, quantity=None, uom_id=None):
        """Batch the waiting receipts that expect the scanned product with this receipt.

        The scanned quantity is split from the first unpicked move line of the product on
        the joined receipt: the remainder keeps its reservation on the source line, the
        split part carries the scanned quantity and is marked picked.
        """
        self.ensure_one()
        batch = self.batch_id
        target_line = self
        product = (
            self.env["product.product"].browse(int(product_id))
            if product_id
            else self.env["product.product"]
        )
        if product:
            candidate_pickings = self._cb_get_candidate_pickings()
            if batch:
                candidate_pickings -= batch.picking_ids
            for other_picking in candidate_pickings:
                candidate = other_picking.move_line_ids.filtered(
                    lambda ml: ml.product_id == product and not ml.picked and ml.quantity > 0.0
                )[:1]
                if not candidate:
                    continue
                if not batch:
                    batch = self.env["stock.picking.batch"].create({
                        "company_id": self.company_id.id,
                        "picking_type_id": self.picking_type_id.id,
                        "picking_ids": [
                            Command.link(self.id),
                            Command.link(other_picking.id),
                        ],
                    })
                else:
                    batch.picking_ids |= other_picking
                qty = float(quantity) if quantity else candidate.quantity
                if uom_id:
                    qty = self.env["uom.uom"].browse(int(uom_id))._compute_quantity(
                        qty, candidate.uom_id
                    )
                remainder = candidate.quantity - qty
                if remainder > 0.0:
                    candidate.write({"quantity": remainder})
                else:
                    candidate.write({"quantity": 0.0, "picked": False})
                split_line = self.env["stock.move.line"].create({
                    "picking_id": other_picking.id,
                    "move_id": candidate.move_id.id,
                    "product_id": candidate.product_id.id,
                    "uom_id": candidate.uom_id.id,
                    "location_id": candidate.location_id.id,
                    "location_dest_id": candidate.location_dest_id.id,
                    "lot_id": candidate.lot_id.id or False,
                    "package_id": candidate.package_id.id or False,
                    "result_package_id": candidate.result_package_id.id or False,
                    "quantity": qty,
                    "picked": True,
                })
                target_line = split_line
                break
        if not batch:
            batch = self.env["stock.picking.batch"].create({
                "company_id": self.company_id.id,
                "picking_type_id": self.picking_type_id.id,
                "picking_ids": [Command.link(self.id)],
            })
        if batch.state == "draft":
            batch.action_confirm()
        action = batch.action_open_picking_batch_client_action()
        action.setdefault("params", {})["initial_line_id"] = target_line.id
        return action

    def _get_stock_barcode_data(self):
        self.ensure_one()
        ptype = self.picking_type_id
        icp = self.env["ir.config_parameter"].sudo()
        groups = self._cb_get_groups()
        # Prepare lines (combine move lines + unreserved move placeholders)
        lines = []
        sorted_mls = self.move_line_ids.sorted(
            key=lambda x: (x.location_id.complete_name or "", x.product_id.default_code or "", x.id)
        )
        move_line_counts = {}
        move_qty_sums = {}
        for ml in sorted_mls:
            if ml.move_id:
                mid = ml.move_id.id
                move_line_counts[mid] = move_line_counts.get(mid, 0) + 1
                move_qty_sums[mid] = move_qty_sums.get(mid, 0.0) + ml.uom_id._compute_quantity(
                    ml.quantity, ml.move_id.uom_id
                )
        shortfall_assigned = set()
        for ml in sorted_mls:
            move = ml.move_id
            if move and move.product_uom_qty > 0:
                if move_line_counts.get(move.id, 0) == 1:
                    demand = move.uom_id._compute_quantity(move.product_uom_qty, ml.uom_id)
                else:
                    shortfall = max(0.0, move.product_uom_qty - move_qty_sums.get(move.id, 0.0))
                    if shortfall > 0.0 and move.id not in shortfall_assigned:
                        shortfall_assigned.add(move.id)
                        extra = move.uom_id._compute_quantity(shortfall, ml.uom_id)
                        demand = ml.quantity + extra
                    else:
                        demand = ml.quantity
            elif move:
                # A move without demand (for example an extra line scanned in barcode mode)
                # has no expected quantity: the line shows as discrepant / faulty.
                demand = 0.0
            else:
                demand = ml.quantity
            lines.append(self._cb_serialize_move_line(ml, demand))

        # Unreserved moves without move lines yet
        for move in self.move_ids.filtered(lambda m: m.state != "cancel" and not m.move_line_ids):
            lines.append(self._cb_serialize_unreserved_move(move))

        src_locations = self.env["stock.location"].search(
            [("id", "child_of", self.location_id.id), ("usage", "=", "internal")]
        )
        dest_locations = self.env["stock.location"].search(
            [("id", "child_of", self.location_dest_id.id), ("usage", "=", "internal")]
        )
        all_internal_locs = self.env["stock.location"].search([
            ("usage", "=", "internal"),
            ("company_id", "in", [False] + self.env.companies.ids),
        ])
        uoms = self.env["uom.uom"].search([], limit=200)
        packages = self._cb_get_tracked_packages()
        owners = (
            self.env["res.partner"].search([("active", "=", True)], limit=100)
            if groups["group_tracking_owner"]
            else self.env["res.partner"].browse()
        )
        nomenclature = self.company_id.nomenclature_id

        data = {
            "model": "stock.picking",
            "res_id": self.id,
            "picking": self._cb_serialize_picking(),
            "config": {
                "barcode_allow_extra_product": bool(ptype.barcode_allow_extra_product),
                "restrict_scan_source_location": ptype.restrict_scan_source_location,
                "restrict_scan_product": bool(ptype.restrict_scan_product),
                "restrict_scan_tracking_number": ptype.restrict_scan_tracking_number,
                "restrict_put_in_pack": ptype.restrict_put_in_pack,
                "restrict_scan_dest_location": ptype.restrict_scan_dest_location,
                "barcode_validation_full": bool(ptype.barcode_validation_full),
                "barcode_validation_all_product_packed": bool(
                    ptype.barcode_validation_all_product_packed
                ),
                "barcode_validation_after_dest_location": bool(
                    ptype.barcode_validation_after_dest_location
                ),
                "show_reserved_sns": bool(ptype.show_reserved_sns),
                "barcode_separator_regex": icp.get_str(
                    "stock_barcode.barcode_separator_regex", "[;,]"
                ),
                "mute_sound": icp.get_bool("stock_barcode.mute_sound_notifications", False),
                "delay_between_scan": (
                    icp.get_int("stock_barcode.delay_between_scan", 2000) or 2000
                ),
            },
            "nomenclature": {
                "id": nomenclature.id if nomenclature else False,
                "name": nomenclature.name if nomenclature else "",
                "is_gs1": bool(
                    nomenclature and getattr(nomenclature, "is_gs1_nomenclature", False)
                ),
            },
            "lines": lines,
            "source_location_ids": src_locations.ids,
            "dest_location_ids": dest_locations.ids,
            "locations": [
                {
                    "id": loc.id,
                    "name": loc.complete_name,
                    "barcode": loc.barcode or "",
                    "usage": loc.usage,
                }
                for loc in (all_internal_locs | self.location_id | self.location_dest_id)
            ],
            "uoms": [{"id": u.id, "name": u.name, "factor": u.factor} for u in uoms],
            "packages": [{"id": p.id, "name": p.name} for p in packages],
            "owners": [{"id": o.id, "name": o.display_name} for o in owners],
            "total_demand": round(sum(ln["demand"] for ln in lines), 4),
            "total_done": round(sum(ln["qty_done"] for ln in lines), 4),
        }
        return self._cb_extend_barcode_payload({"data": data, "groups": groups})

    # ------------------------------------------------------------------
    # Line edit, Quants in Stock picker, Put In Pack, Validate, Scrap, Lots
    # ------------------------------------------------------------------

    @api.model
    def cb_get_line_edit_context(self, picking_id, product_id, location_id=None):
        """Return stock quants & product details for the Line Edit Form."""
        picking = self.browse(int(picking_id))
        product = self.env["product.product"].browse(int(product_id)) if product_id else None
        quants = []
        packaging_uoms = []
        if product and product.exists():
            dom = [
                ("product_id", "=", product.id),
                ("quantity", ">", 0.0),
                ("location_id.usage", "=", "internal"),
                ("company_id", "in", self.env.companies.ids),
            ]
            if picking.location_id and picking.location_id.usage == "internal":
                dom.append(("location_id", "child_of", picking.location_id.id))
            for q in self.env["stock.quant"].search(dom, limit=30):
                avail = max(0.0, q.quantity - q.reserved_quantity)
                quants.append({
                    "id": q.id,
                    "location_id": q.location_id.id,
                    "location_name": q.location_id.complete_name,
                    "lot_id": q.lot_id.id or False,
                    "lot_name": q.lot_id.name if q.lot_id else "",
                    "package_id": q.package_id.id or False,
                    "package_name": q.package_id.name if q.package_id else "",
                    "owner_id": q.owner_id.id or False,
                    "owner_name": q.owner_id.display_name if q.owner_id else "",
                    "quantity": round(q.quantity, 2),
                    "available_quantity": round(avail, 2),
                    "uom_name": q.uom_id.name,
                })
            # Packaging UoMs if defined on product
            if hasattr(product, "uom_ids"):
                for uom in product.uom_ids.filtered(lambda u: u != product.uom_id)[:2]:
                    factor = product.uom_id._compute_quantity(1.0, uom)
                    qty_per_pack = (
                        uom._compute_quantity(1.0, product.uom_id) if factor else 1.0
                    )
                    if qty_per_pack > 1.0:
                        packaging_uoms.append({
                            "id": uom.id,
                            "name": uom.name,
                            "qty": round(qty_per_pack, 2),
                        })
        return {"quants": quants, "packaging_uoms": packaging_uoms}

    @api.model
    def _cb_serialize_search_product(self, p):
        return {
            "id": p.id,
            "name": p.name,
            "default_code": p.default_code or "",
            "barcode": p.barcode or "",
            "uom_id": p.uom_id.id,
            "uom_name": p.uom_id.name,
            "tracking": p.tracking if p.tracking in ("lot", "serial") else "none",
            "has_image": bool(p.image_128),
            "image_url": f"/web/image/product.product/{p.id}/image_128" if p.image_128 else "",
        }

    @api.model
    def cb_search_products(self, query="", limit=30, extra_domain=None):
        dom = [("is_storable", "=", True)]
        if extra_domain:
            dom += list(extra_domain)
        if query:
            dom += [
                "|",
                "|",
                ("name", "ilike", query),
                ("default_code", "ilike", query),
                ("barcode", "ilike", query),
            ]
        prods = self.env["product.product"].search(dom, limit=limit)
        return [self._cb_serialize_search_product(p) for p in prods]

    def _cb_extra_line_write_fields(self):
        return ()

    def _cb_prepare_new_lot_vals(self, lot_name, product_id, vals):
        return {
            "name": lot_name,
            "product_id": int(product_id),
            "company_id": self.company_id.id,
        }

    def cb_save_line(self, vals):
        """Create or update a transfer move line and auto-assign current operator (R12)."""
        self.ensure_one()
        if self.state in ("done", "cancel"):
            raise UserError(_("This transfer is already closed."))
        if not self.user_id:
            self.user_id = self.env.uid

        line_id = vals.get("line_id")
        qty = float(vals.get("qty_done", 0.0))
        if qty < 0:
            qty = 0.0
        lot_id = vals.get("lot_id") or False
        lot_name = (vals.get("lot_name") or "").strip()
        if lot_name and not lot_id and vals.get("product_id"):
            existing_lot = self.env["stock.lot"].search(
                [
                    ("name", "=", lot_name),
                    ("product_id", "=", int(vals["product_id"])),
                    ("company_id", "in", [False, self.company_id.id]),
                ],
                limit=1,
            )
            if existing_lot:
                lot_id = existing_lot.id
            elif self.picking_type_id.use_create_lots:
                created_lot = self.env["stock.lot"].create(
                    self._cb_prepare_new_lot_vals(lot_name, vals["product_id"], vals)
                )
                lot_id = created_lot.id

        write_vals = {
            "quantity": qty,
            "picked": qty > 0.0,
        }
        allowed_keys = (
            "location_id",
            "location_dest_id",
            "package_id",
            "result_package_id",
            "owner_id",
            "uom_id",
            "location_processed",
            *self._cb_extra_line_write_fields(),
        )
        for key in allowed_keys:
            if key in vals and vals[key] is not None:
                write_vals[key] = vals[key] or False
        if lot_id:
            write_vals["lot_id"] = lot_id
            write_vals["lot_name"] = False
        elif lot_name:
            write_vals["lot_name"] = lot_name

        if isinstance(line_id, int):
            ml = self.env["stock.move.line"].browse(line_id).exists()
            if ml and ml.picking_id == self:
                ml.write(write_vals)
                if vals.get("outermost_result_package_id"):
                    ml.outermost_result_package_id = int(vals["outermost_result_package_id"])
                return self._get_stock_barcode_data()

        # New move line or placeholder move_<id>
        move = None
        if isinstance(line_id, str) and line_id.startswith("move_"):
            move = self.env["stock.move"].browse(int(line_id.split("_")[1])).exists()
        product_id = int(vals["product_id"]) if vals.get("product_id") else (
            move.product_id.id if move else False
        )
        if not product_id:
            raise UserError(_("Choose a product before saving the line."))
        product = self.env["product.product"].browse(product_id)
        if not move:
            # Reuse an existing move only while its demand is not already covered by the
            # current lines; otherwise the new line is an extra (demand-less) line.
            for candidate_move in self.move_ids.filtered(
                lambda m: m.product_id == product and m.state != "cancel"
            ):
                if candidate_move.product_uom_qty <= 0.0:
                    continue
                covered = sum(
                    ml.uom_id._compute_quantity(ml.quantity, candidate_move.uom_id)
                    for ml in candidate_move.move_line_ids
                )
                if candidate_move.uom_id.compare(covered, candidate_move.product_uom_qty) < 0:
                    move = candidate_move
                    break
        if not move:
            move = self.env["stock.move"].create({
                "picking_id": self.id,
                "product_id": product.id,
                "product_uom_qty": 0.0,
                "uom_id": vals.get("uom_id") or product.uom_id.id,
                "location_id": vals.get("location_id") or self.location_id.id,
                "location_dest_id": vals.get("location_dest_id") or self.location_dest_id.id,
            })
        create_vals = {
            "picking_id": self.id,
            "move_id": move.id,
            "product_id": product.id,
            "uom_id": vals.get("uom_id") or move.uom_id.id,
            "location_id": vals.get("location_id") or move.location_id.id,
            "location_dest_id": vals.get("location_dest_id") or move.location_dest_id.id,
            **write_vals,
        }
        ml = self.env["stock.move.line"].create(create_vals)
        if vals.get("outermost_result_package_id"):
            ml.outermost_result_package_id = int(vals["outermost_result_package_id"])
        return self._get_stock_barcode_data()

    def cb_delete_line(self, line_id):
        self.ensure_one()
        if isinstance(line_id, int):
            ml = self.env["stock.move.line"].browse(line_id).exists()
            if ml and ml.picking_id == self:
                move = ml.move_id
                ml.unlink()
                # Drop a leftover demand-less move (extra line) once its lines are gone.
                if (
                    move
                    and move.picking_id == self
                    and move.product_uom_qty <= 0.0
                    and not move.move_line_ids
                    and move.state not in ("done", "cancel")
                ):
                    move.unlink()
        return self._get_stock_barcode_data()

    def cb_put_in_pack(self, package_id=None, package_type_id=None):
        self.ensure_one()
        if not self.user_id:
            self.user_id = self.env.uid
        picked_unpacked = self.move_line_ids.filtered(
            lambda ml: ml.picked and ml.quantity > 0 and not ml.result_package_id
        )
        if not picked_unpacked:
            raise UserError(_("Scan or confirm at least one unpacked item before packing."))
        if package_id:
            pkg = self.env["stock.package"].browse(int(package_id))
        else:
            pkg_vals = {}
            if package_type_id:
                pkg_vals["package_type_id"] = int(package_type_id)
            pkg = self.env["stock.package"].create(pkg_vals)
        picked_unpacked.write({"result_package_id": pkg.id})
        payload = self._get_stock_barcode_data()
        payload["package"] = {"id": pkg.id, "name": pkg.name}
        return payload

    def cb_generate_lots(self, line_id, first_lot, count=1):
        self.ensure_one()
        count = max(1, int(count or 1))
        first_lot = (first_lot or "").strip()
        if not first_lot:
            raise UserError(_("Enter a starting lot or serial number."))
        ml = (
            self.env["stock.move.line"].browse(int(line_id)).exists()
            if isinstance(line_id, int)
            else None
        )
        if not ml or ml.picking_id != self:
            raise UserError(_("Select a valid tracked line."))
        prod = ml.product_id
        # Generate sequential names if trailing digits exist
        match = re.match(r"^(.*?)(\d+)$", first_lot)
        names = []
        if match and count > 1:
            prefix, num_str = match.group(1), match.group(2)
            base_num = int(num_str)
            width = len(num_str)
            for idx in range(count):
                names.append(f"{prefix}{str(base_num + idx).zfill(width)}")
        else:
            names = [first_lot] if count == 1 else [f"{first_lot}-{i + 1}" for i in range(count)]

        spare_lines = list(
            ml.move_id.move_line_ids.filtered(
                lambda x: x.id != ml.id and not x.lot_id and not x.picked
            )
        )
        for idx, name in enumerate(names):
            lot = self.env["stock.lot"].search(
                [("name", "=", name), ("product_id", "=", prod.id)], limit=1
            )
            if not lot:
                lot = self.env["stock.lot"].create({
                    "name": name,
                    "product_id": prod.id,
                    "company_id": self.company_id.id,
                })
            if idx == 0:
                ml.write({
                    "lot_id": lot.id,
                    "quantity": 1.0 if prod.tracking == "serial" else (ml.quantity or 1.0),
                    "picked": True,
                })
            elif spare_lines:
                spare = spare_lines.pop(0)
                spare.write({"lot_id": lot.id, "quantity": 1.0, "picked": True})
            else:
                self.env["stock.move.line"].create({
                    "picking_id": self.id,
                    "move_id": ml.move_id.id,
                    "product_id": prod.id,
                    "uom_id": ml.uom_id.id,
                    "location_id": ml.location_id.id,
                    "location_dest_id": ml.location_dest_id.id,
                    "lot_id": lot.id,
                    "quantity": 1.0,
                    "picked": True,
                })
        return self._get_stock_barcode_data()

    def cb_scrap_product(self, product_id, quantity, location_id=None, lot_id=None):
        self.ensure_one()
        product = self.env["product.product"].browse(int(product_id))
        qty = float(quantity or 0.0)
        if not product.exists() or qty <= 0:
            raise UserError(_("Select a product and a positive quantity to scrap."))
        scrap_loc = self.company_id.scrap_location_id
        if not scrap_loc:
            scrap_loc = self.env["stock.location"].search(
                [
                    ("usage", "=", "inventory"),
                    ("company_id", "in", [False, self.company_id.id]),
                ],
                limit=1,
            )
        if not scrap_loc:
            raise UserError(_("No scrap location is configured for this company."))
        src_loc = (
            self.env["stock.location"].browse(int(location_id))
            if location_id
            else self.location_id
        )
        scrap_move = self.env["stock.move"].create({
            "product_id": product.id,
            "product_uom_qty": qty,
            "quantity": qty,
            "uom_id": product.uom_id.id,
            "location_id": src_loc.id,
            "location_dest_id": scrap_loc.id,
            "company_id": self.company_id.id,
            "is_scrap": True,
            "origin": self.name,
            "picking_id": False,
        })
        scrap_move._action_scrap()
        return self._get_stock_barcode_data()

    def _cb_post_validate_kit_hook(self):
        return None

    def cb_validate_transfer(self, create_backorder=None):
        """Validate transfer with optional explicit backorder choice ('yes'/'no'/None)."""
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return {"status": "done", "data": self._get_stock_barcode_data()}
        kit_res = self._cb_post_validate_kit_hook()
        if kit_res is not None:
            return kit_res
        ptype = self.picking_type_id
        picked_lines = self.move_line_ids.filtered(lambda ml: ml.picked and ml.quantity > 0)
        if not picked_lines:
            if not ptype.barcode_validation_full and self.move_ids:
                raise UserError(_("Scan at least one product before validating this transfer."))
            # Full validation: mark all moves picked
            for move in self.move_ids.filtered(lambda m: m.state != "cancel"):
                if move.move_line_ids:
                    move.move_line_ids.write({"picked": True})
                else:
                    self.env["stock.move.line"].create({
                        "picking_id": self.id,
                        "move_id": move.id,
                        "product_id": move.product_id.id,
                        "uom_id": move.uom_id.id,
                        "location_id": move.location_id.id,
                        "location_dest_id": move.location_dest_id.id,
                        "quantity": move.product_uom_qty,
                        "picked": True,
                    })
            picked_lines = self.move_line_ids.filtered(lambda ml: ml.picked and ml.quantity > 0)

        # R4 gates: packing & destination enforcement
        if self.env.user.has_group("stock.group_tracking_lot") and (
            ptype.restrict_put_in_pack == "mandatory"
            or ptype.barcode_validation_all_product_packed
        ):
            if picked_lines.filtered(lambda ml: not ml.result_package_id):
                raise UserError(_("Every processed product must be placed in a package first."))
        if (
            self.env.user.has_group("stock.group_stock_multi_locations")
            and ptype.code != "outgoing"
            and (
                ptype.restrict_scan_dest_location == "mandatory"
                or ptype.barcode_validation_after_dest_location
            )
        ):
            if picked_lines.filtered(lambda ml: not ml.location_processed):
                raise UserError(_("Scan a destination location for every processed item first."))

        # R11 trim over-reserved unpicked lines
        self.move_ids.post_barcode_process()

        # Check for incomplete moves when caller didn't specify backorder choice yet
        incomplete = []
        for move in self.move_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            done_qty = sum(
                ml.uom_id._compute_quantity(ml.quantity, move.uom_id)
                for ml in move.move_line_ids.filtered("picked")
            )
            if done_qty < move.product_uom_qty:
                incomplete.append({
                    "move_id": move.id,
                    "product_name": move.product_id.display_name,
                    "done": round(done_qty, 2),
                    "demand": round(move.product_uom_qty, 2),
                    "backorder": round(move.product_uom_qty - done_qty, 2),
                    "uom_name": move.uom_id.name,
                })

        if incomplete and create_backorder is None and ptype.create_backorder == "ask":
            return {
                "status": "backorder_required",
                "policy": ptype.create_backorder,
                "incomplete_lines": incomplete,
            }

        ctx = dict(self.env.context, skip_sms=True, from_stock_barcode=True)
        if create_backorder == "no" or ptype.create_backorder == "never":
            ctx["cancel_backorder"] = True
            ctx["skip_backorder"] = True
        elif create_backorder == "yes" or ptype.create_backorder == "always":
            ctx["cancel_backorder"] = False
            ctx["skip_backorder"] = True

        res = self.with_context(ctx).button_validate()
        if isinstance(res, dict):
            if res.get("res_model") == "stock.backorder.confirmation":
                wiz = self.env["stock.backorder.confirmation"].browse(res["res_id"])
                if create_backorder == "no" or ptype.create_backorder == "never":
                    wiz.with_context(ctx).process_cancel_backorder()
                else:
                    wiz.with_context(ctx).process()
            else:
                return {"status": "action", "action": res, "data": self._get_stock_barcode_data()}
        return {"status": "done", "state": self.state, "data": self._get_stock_barcode_data()}

    # ------------------------------------------------------------------
    # Backwards-compatible server-side scan method (kept for API tests)
    # ------------------------------------------------------------------

    @api.model
    def complete_barcode_scan(self, picking_id, barcode, active_location_id=False, qty=1.0):
        picking = self.browse(int(picking_id))
        if not picking.exists():
            raise UserError(_("Transfer not found."))
        code = (barcode or "").strip()
        if not code:
            raise UserError(_("Empty barcode scanned."))

        log_model = self.env["complete.barcode.scan.log"]
        cmd = COMMAND_MAP.get(code.upper())
        if cmd:
            if cmd == "validate":
                picking.cb_validate_transfer(create_backorder="yes")
                msg = _("Transfer validated via command barcode.")
            elif cmd == "put_in_pack":
                res_pack = picking.cb_put_in_pack()
                msg = _("Items packed into %(pkg)s.", pkg=res_pack["package"]["name"])
            else:
                msg = _("Command %(cmd)s triggered.", cmd=cmd)
            log_model.create({
                "barcode": code,
                "matched_kind": "command",
                "picking_id": picking.id,
                "message": msg,
            })
            payload = picking._get_stock_barcode_data()["data"]
            return {
                "status": "success",
                "matched_kind": "command",
                "command": cmd,
                "message": msg,
                "active_location_id": active_location_id,
                "picking": payload,
            }

        loc = self.env["stock.location"].search([("barcode", "=", code)], limit=1)
        if loc:
            log_model.create({
                "barcode": code,
                "matched_kind": "location",
                "picking_id": picking.id,
                "location_id": loc.id,
                "message": _("Active location switched to %(loc)s.", loc=loc.complete_name),
            })
            payload = picking._get_stock_barcode_data()["data"]
            return {
                "status": "success",
                "matched_kind": "location",
                "message": _("Location selected: %(loc)s", loc=loc.complete_name),
                "active_location_id": loc.id,
                "picking": payload,
            }

        pkg = self.env["stock.package"].search([("name", "=", code)], limit=1)
        if pkg:
            log_model.create({
                "barcode": code,
                "matched_kind": "package",
                "picking_id": picking.id,
                "message": _("Package scanned: %(pkg)s.", pkg=pkg.name),
            })
            payload = picking._get_stock_barcode_data()["data"]
            return {
                "status": "success",
                "matched_kind": "package",
                "package_id": pkg.id,
                "message": _("Package scanned: %(pkg)s", pkg=pkg.name),
                "active_location_id": active_location_id,
                "picking": payload,
            }

        prod = self.env["product.product"]._cb_find_by_barcode(code)
        if prod:
            step = float(qty or 1.0)
            target_loc = int(active_location_id) if active_location_id else False
            ml = picking.move_line_ids.filtered(
                lambda x: x.product_id == prod
                and (
                    not target_loc
                    or x.location_id.id == target_loc
                    or x.location_dest_id.id == target_loc
                )
            )[:1]
            if ml:
                new_qty = (ml.quantity if ml.picked else 0.0) + step
                picking.cb_save_line({"line_id": ml.id, "qty_done": new_qty})
            else:
                if not picking.picking_type_id.barcode_allow_extra_product and picking.move_ids:
                    raise UserError(_("This product is not planned for this transfer."))
                picking.cb_save_line({
                    "product_id": prod.id,
                    "qty_done": step,
                    "location_id": (
                        target_loc
                        if target_loc and picking.picking_type_id.code != "incoming"
                        else picking.location_id.id
                    ),
                    "location_dest_id": (
                        target_loc
                        if target_loc and picking.picking_type_id.code == "incoming"
                        else picking.location_dest_id.id
                    ),
                })
            log_model.create({
                "barcode": code,
                "matched_kind": "product",
                "picking_id": picking.id,
                "product_id": prod.id,
                "location_id": target_loc or False,
                "quantity_delta": step,
                "message": _("Scanned %(prod)s (+%(qty)g).", prod=prod.display_name, qty=step),
            })
            payload = picking._get_stock_barcode_data()["data"]
            return {
                "status": "success",
                "matched_kind": "product",
                "message": _("Scanned %(prod)s", prod=prod.display_name),
                "active_location_id": active_location_id,
                "picking": payload,
            }

        lot = self.env["stock.lot"].search([("name", "=", code)], limit=1)
        if lot:
            ml = picking.move_line_ids.filtered(lambda x: x.product_id == lot.product_id)[:1]
            if ml:
                ml.write({"lot_id": lot.id, "picked": True, "quantity": ml.quantity or 1.0})
            log_model.create({
                "barcode": code,
                "matched_kind": "lot",
                "picking_id": picking.id,
                "product_id": lot.product_id.id,
                "message": _("Lot assigned: %(lot)s.", lot=lot.name),
            })
            payload = picking._get_stock_barcode_data()["data"]
            return {
                "status": "success",
                "matched_kind": "lot",
                "message": _("Lot assigned: %(lot)s", lot=lot.name),
                "active_location_id": active_location_id,
                "picking": payload,
            }

        log_model.create({
            "barcode": code,
            "matched_kind": "unknown",
            "picking_id": picking.id,
            "message": _("Unrecognized barcode: %(code)s.", code=code),
        })
        payload = picking._get_stock_barcode_data()["data"]
        return {
            "status": "warning",
            "matched_kind": "unknown",
            "message": _("Unrecognized barcode: %(code)s", code=code),
            "active_location_id": active_location_id,
            "picking": payload,
        }


class StockPickingBatchBarcode(models.Model):
    _inherit = "stock.picking.batch"

    def action_open_picking_batch_client_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "stock_barcode_client_action",
            "target": "fullscreen",
            "params": {
                "model": "stock.picking.batch",
                "res_id": self.id,
                "active_id": self.id,
            },
        }

    def _default_location(self):
        """Source location of the batch's reference (first) picking."""
        self.ensure_one()
        return self.picking_ids[0].location_id if self.picking_ids else self.env["stock.location"]

    def _default_dest_location(self, line_picking=None):
        """Destination location of the selected line's picking, falling back to the batch's
        reference (first) picking."""
        self.ensure_one()
        if line_picking:
            return line_picking.location_dest_id
        if self.picking_ids:
            return self.picking_ids[0].location_dest_id
        return self.env["stock.location"]

    def _cb_get_scrap_context(self, line_picking=None):
        self.ensure_one()
        source_location = (
            self._default_dest_location(line_picking)
            if self.state == "done"
            else self._default_location()
        )
        return {
            "default_location_id": source_location.id,
            "default_location_dest_id": self.company_id.scrap_location_id.id,
            "default_quantity": 1.0,
            "default_is_scrap": True,
        }

    def canScrap(self):
        self.ensure_one()
        ptype = self.picking_type_id or self.picking_ids[:1].picking_type_id
        base_rule = self.state not in ("draft", "cancel") and (
            ptype.code != "incoming" or self.state == "done"
        )
        return bool(self.picking_ids) and bool(base_rule)

    def _cb_get_batch_print_actions(self):
        self.ensure_one()
        return [
            {
                "key": "batch_transfer",
                "label": _("Print Batch Transfer"),
                "report": "stock.action_report_picking_batch",
                "builtin": True,
            },
            {
                "key": "batch_labels",
                "label": _("Print Product Labels"),
                "method": "cb_open_batch_label_wizard",
                "builtin": True,
            },
        ]

    def cb_open_batch_label_wizard(self):
        self.ensure_one()
        first = self.picking_ids[:1]
        if first and hasattr(first, "action_open_label_type"):
            return first.action_open_label_type()
        return False

    def _cb_serialize_batch(self):
        self.ensure_one()
        ptype = self.picking_type_id or self.picking_ids[:1].picking_type_id
        first = self.picking_ids[:1]
        return {
            "id": self.id,
            "name": self.name,
            "origin": "",
            "state": self.state,
            "is_batch": True,
            "company_id": self.company_id.id,
            "partner_id": False,
            "partner_name": "",
            "note": "",
            "picking_warning": "",
            "location_id": first.location_id.id if first else False,
            "location_name": first.location_id.complete_name if first else "",
            "location_dest_id": first.location_dest_id.id if first else False,
            "location_dest_name": first.location_dest_id.complete_name if first else "",
            "picking_type_id": ptype.id if ptype else False,
            "picking_type_name": ptype.name if ptype else "",
            "picking_type_code": ptype.code if ptype else "",
            "create_backorder": ptype.create_backorder if ptype else "ask",
            "use_create_lots": bool(ptype.use_create_lots) if ptype else False,
            "use_existing_lots": bool(ptype.use_existing_lots) if ptype else True,
            "has_signature": False,
            "show_allocation": False,
            "print_actions": self._cb_get_batch_print_actions(),
            "can_scrap": self.canScrap(),
            "scrap_context": self._cb_get_scrap_context(),
            "candidate_pickings": [
                {"id": picking.id, "name": picking.name}
                for picking in first._cb_get_candidate_pickings()
            ]
            if first
            else [],
            "batchable_product_ids": first._cb_batchable_product_ids(
                first._cb_get_candidate_pickings()
            )
            if first
            else [],
        }

    def _get_stock_barcode_data(self):
        self.ensure_one()
        first = self.picking_ids[:1]
        base_payload = (
            first._get_stock_barcode_data()
            if first
            else {
                "data": {
                    "config": {},
                    "nomenclature": {"id": False, "name": "", "is_gs1": False},
                    "lines": [],
                    "source_location_ids": [],
                    "dest_location_ids": [],
                    "locations": [],
                    "uoms": [],
                    "packages": [],
                    "owners": [],
                },
                "groups": self.env["stock.picking"]._cb_get_groups(),
            }
        )
        all_lines = []
        src_ids = set()
        dest_ids = set()
        for pick in self.picking_ids:
            pdata = pick._get_stock_barcode_data()["data"]
            all_lines.extend(pdata.get("lines", []))
            src_ids.update(pdata.get("source_location_ids", []))
            dest_ids.update(pdata.get("dest_location_ids", []))
        data = base_payload["data"]
        data.update({
            "model": "stock.picking.batch",
            "res_id": self.id,
            "picking": self._cb_serialize_batch(),
            "lines": all_lines,
            "source_location_ids": sorted(src_ids),
            "dest_location_ids": sorted(dest_ids),
            "total_demand": round(sum(ln["demand"] for ln in all_lines), 4),
            "total_done": round(sum(ln["qty_done"] for ln in all_lines), 4),
        })
        return {"data": data, "groups": base_payload["groups"]}

    def action_cancel_from_barcode(self):
        self.ensure_one()
        wiz = self.env["stock_barcode.cancel.operation"].create({"batch_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": _("Cancel Batch Transfer"),
            "res_model": "stock_barcode.cancel.operation",
            "res_id": wiz.id,
            "views": [[False, "form"]],
            "view_mode": "form",
            "target": "new",
        }

    def cb_put_in_pack(self, package_id=None, package_type_id=None):
        self.ensure_one()
        picked = self.picking_ids.mapped("move_line_ids").filtered(
            lambda ml: ml.picked and ml.quantity > 0 and not ml.result_package_id
        )
        if not picked:
            raise UserError(_("Scan or confirm at least one unpacked item before packing."))
        pkg = (
            self.env["stock.package"].browse(int(package_id))
            if package_id
            else self.env["stock.package"].create(
                {"package_type_id": int(package_type_id)} if package_type_id else {}
            )
        )
        picked.write({"result_package_id": pkg.id})
        payload = self._get_stock_barcode_data()
        payload["package"] = {"id": pkg.id, "name": pkg.name}
        return payload

    def cb_validate_transfer(self, create_backorder=None):
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return {"status": "done", "state": self.state}
        if (
            getattr(self, "quality_check_todo", False)
            and not self.env.user.has_group("quality.group_quality_manager")
        ):
            act = self.with_context(barcode_view=True).action_open_quality_check_wizard()
            if isinstance(act, dict):
                return {"status": "action", "action": act, "data": self._get_stock_barcode_data()}
        ctx = {"skip_sms": True, "from_stock_barcode": True, "barcode_view": True}
        res = self.with_context(**ctx).action_done()
        if isinstance(res, dict):
            return {"status": "action", "action": res, "data": self._get_stock_barcode_data()}
        return {"status": "done", "state": self.state}
