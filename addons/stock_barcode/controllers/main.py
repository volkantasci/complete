# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import io

from odoo import _, http
from odoo.http import request
from reportlab.graphics.barcode import code128
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from werkzeug.exceptions import NotFound

OPERATIONAL_COMMANDS = [
    ("OCDMENU", "Main Menu"),
    ("OBTVALI", "Validate"),
    ("OBTPACK", "Put In Pack"),
    ("OCDCANC", "Cancel"),
    ("OBTSCRA", "Scrap"),
    ("OBTRETU", "Return Products"),
    ("OBTPRSL", "Print Delivery Slip"),
    ("OBTPROP", "Print Picking Operations"),
    ("OBTAPPLY", "Apply Inventory"),
    ("OBTWREV", "Wait a Review"),
    ("OBTUPCK", "Unpack"),
]


class StockBarcodeController(http.Controller):
    def _require_barcode_user(self):
        if not request.env.user.has_group("stock_barcode.group_barcode_user"):
            raise NotFound()

    @http.route("/stock_barcode/get_main_menu_data", type="jsonrpc", auth="user")
    def get_main_menu_data(self):
        self._require_barcode_user()
        user = request.env.user
        icp = request.env["ir.config_parameter"].sudo()
        mute = icp.get_bool("stock_barcode.mute_sound_notifications", False)
        action = request.env.ref(
            "stock_barcode.stock_barcode_action_main_menu", raise_if_not_found=False
        )
        show_demo_banner = True
        if action and action.params:
            try:
                params = (
                    action.params
                    if isinstance(action.params, dict)
                    else ast.literal_eval(str(action.params))
                )
                show_demo_banner = bool(params.get("message_demo_barcodes", True))
            except Exception:
                show_demo_banner = True
        demo_active = bool(
            request.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "stock"), ("demo", "=", True)], limit=1)
        )
        return {
            "groups": self._cb_main_menu_groups(user),
            "play_sound": not mute,
            "quant_count": request.env["stock.quant"]._cb_due_uncounted_count(),
            "show_demo_banner": show_demo_banner,
            "demo_active": demo_active,
        }

    @http.route("/stock_barcode/rid_of_message_demo_barcodes", type="jsonrpc", auth="user")
    def rid_of_message_demo_barcodes(self):
        self._require_barcode_user()
        action = request.env.ref(
            "stock_barcode.stock_barcode_action_main_menu", raise_if_not_found=False
        )
        if action:
            action.sudo().write({"params": "{'message_demo_barcodes': False}"})
        return {"dismissed": True}

    def _cb_main_menu_groups(self, user):
        return {
            "locations": user.has_group("stock.group_stock_multi_locations"),
            "package": user.has_group("stock.group_tracking_lot"),
            "tracking": user.has_group("stock.group_production_lot"),
            "uom": user.has_group("uom.group_uom"),
        }

    def _scan_main_menu_record(self, code, parsed_code, companies):
        """Extension point allowing bridge modules to match scanned records before pickings."""
        return None

    @http.route("/stock_barcode/scan_from_main_menu", type="jsonrpc", auth="user")
    def scan_from_main_menu(self, barcode):
        self._require_barcode_user()
        code = (barcode or "").strip()
        if not code:
            return {"warning": _("Scan a barcode to continue.")}
        env = request.env
        user = env.user
        companies = env.companies.ids

        # Parse via company nomenclature when available
        nomenclature = env.company.nomenclature_id
        parsed_code = code
        if nomenclature:
            parsed = nomenclature.parse_barcode(code)
            if isinstance(parsed, dict) and parsed.get("base_code"):
                parsed_code = parsed["base_code"]

        bridge_hit = self._scan_main_menu_record(code, parsed_code, companies)
        if bridge_hit is not None:
            return bridge_hit

        # 1. Batch transfer reference
        if user.has_group("stock.group_stock_picking_batch"):
            batch = env["stock.picking.batch"].search(
                [("name", "=", code), ("company_id", "in", companies)], limit=1
            )
            if batch:
                return {"action": batch.action_open_picking_batch_client_action()}

        # 2. Transfer reference
        picking = env["stock.picking"].search(
            [("name", "=", code), ("company_id", "in", companies)], limit=1
        )
        if picking:
            return {"action": picking.action_open_picking_client_action()}

        # 3. Operation type barcode -> create & open new transfer
        ptype = env["stock.picking.type"].search(
            [("barcode", "=", code), ("company_id", "in", companies)], limit=1
        )
        if ptype:
            return {"action": env["stock.picking"].action_open_new_picking(ptype.id)}

        # 4. Internal storage location barcode -> create confirmed internal transfer from location
        if user.has_group("stock.group_stock_multi_locations"):
            loc = env["stock.location"].search(
                [
                    ("barcode", "=", code),
                    ("usage", "=", "internal"),
                    ("company_id", "in", [False] + companies),
                ],
                limit=1,
            )
            if loc:
                int_type = env["stock.picking.type"].search(
                    [("code", "=", "internal"), ("company_id", "in", companies)], limit=1
                )
                if not int_type:
                    return {
                        "warning": _(
                            "Ask an inventory administrator to set up an internal operation type."
                        )
                    }
                top_dest = loc
                while top_dest.location_id and top_dest.location_id.usage == "internal":
                    top_dest = top_dest.location_id
                new_pick = env["stock.picking"].create({
                    "picking_type_id": int_type.id,
                    "location_id": loc.id,
                    "location_dest_id": top_dest.id,
                    "user_id": user.id,
                })
                new_pick.action_confirm()
                return {"action": new_pick.action_open_picking_client_action()}

        # 5. Product barcode or packaging UoM
        product = env["product.product"]._cb_find_by_barcode(parsed_code)
        if not product and parsed_code != code:
            product = env["product.product"]._cb_find_by_barcode(code)
        if product:
            action = env.ref("stock_barcode.stock_quant_action_locate").read()[0]
            action["domain"] = [
                ("product_id", "=", product.id),
                ("location_id.usage", "=", "internal"),
                ("quantity", ">", 0),
            ]
            action["name"] = product.display_name
            return {"action": action}

        # 6. Lot / Serial number
        if user.has_group("stock.group_production_lot"):
            lots = env["stock.lot"].search(
                [("name", "=", code), ("company_id", "in", [False] + companies)]
            )
            if lots:
                if len(lots) == 1:
                    return {
                        "action": {
                            "type": "ir.actions.act_window",
                            "res_model": "stock.lot",
                            "res_id": lots.id,
                            "views": [[False, "form"]],
                            "target": "current",
                        }
                    }
                return {
                    "action": {
                        "type": "ir.actions.act_window",
                        "res_model": "stock.lot",
                        "domain": [("id", "in", lots.ids)],
                        "views": [[False, "kanban"], [False, "form"]],
                        "target": "current",
                    }
                }

        # 7. Package name
        if user.has_group("stock.group_tracking_lot"):
            pkg = env["stock.package"].search([("name", "=", code)], limit=1)
            if pkg:
                return {
                    "action": {
                        "type": "ir.actions.act_window",
                        "res_model": "stock.package",
                        "res_id": pkg.id,
                        "views": [[False, "form"]],
                        "target": "current",
                    }
                }

        # 8. Contact barcode -> pending transfers for that contact
        partner = env["res.partner"].search([("barcode", "=", code)], limit=1)
        if partner:
            commercial = partner.commercial_partner_id
            pending = env["stock.picking"].search([
                ("partner_id", "child_of", commercial.id),
                ("state", "in", ("assigned", "confirmed", "waiting")),
                ("company_id", "in", companies),
            ])
            if not pending:
                return {
                    "warning": _(
                        "Contact %(name)s currently has no pending transfers.",
                        name=partner.display_name,
                    )
                }
            action = env.ref("stock_barcode.stock_picking_action_kanban").read()[0]
            action["domain"] = [("id", "in", pending.ids)]
            action["name"] = partner.display_name
            return {"action": action}

        # 9. No match
        if user.has_group("stock.group_stock_multi_locations"):
            msg = _(
                "No transfer, product, or storage location matches barcode '%(code)s'.",
                code=code,
            )
        else:
            msg = _("No transfer or product matches barcode '%(code)s'.", code=code)
        return {"warning": msg}

    def _dispatch_get_barcode_data(self, model, res_id=False, context=None):
        tz = (context or {}).get("tz") if isinstance(context, dict) else None
        ctx = {"tz": tz} if tz else {}
        if model == "stock.picking" and res_id:
            return (
                request.env["stock.picking"]
                .with_context(**ctx)
                .browse(int(res_id))
                ._get_stock_barcode_data()
            )
        if model == "stock.picking.batch" and res_id:
            return (
                request.env["stock.picking.batch"]
                .with_context(**ctx)
                .browse(int(res_id))
                ._get_stock_barcode_data()
            )
        if model == "stock.quant":
            return request.env["stock.quant"].with_context(**ctx)._get_stock_barcode_data()
        return None

    def _dispatch_save_barcode_data(
        self, model, res_id=False, write_field=None, write_vals=None, tz=None
    ):
        ctx = {"tz": tz} if tz else {}
        if model == "stock.quant":
            return request.env["stock.quant"].with_context(**ctx).barcode_write(write_vals or [])
        if model == "stock.picking" and res_id:
            picking = request.env["stock.picking"].browse(int(res_id))
            if isinstance(write_vals, dict):
                return picking.cb_save_line(write_vals)
            if isinstance(write_vals, list):
                for entry in write_vals:
                    if isinstance(entry, dict):
                        picking.cb_save_line(entry)
                return picking._get_stock_barcode_data()
            return picking._get_stock_barcode_data()
        if model == "stock.picking.batch" and res_id:
            batch = request.env["stock.picking.batch"].browse(int(res_id))
            if isinstance(write_vals, dict):
                target_id = write_vals.get("picking_id") or batch.picking_ids[:1].id
                if target_id:
                    request.env["stock.picking"].browse(int(target_id)).cb_save_line(write_vals)
            elif isinstance(write_vals, list):
                for entry in write_vals:
                    if isinstance(entry, dict):
                        target_id = entry.get("picking_id") or batch.picking_ids[:1].id
                        if target_id:
                            request.env["stock.picking"].browse(int(target_id)).cb_save_line(entry)
            return batch._get_stock_barcode_data()
        return None

    def _cb_serialize_lookup_product(self, prod):
        return {
            "id": prod.id,
            "name": prod.name,
            "default_code": prod.default_code or "",
            "barcode": prod.barcode or "",
            "uom_id": prod.uom_id.id,
            "uom_name": prod.uom_id.name,
            "tracking": prod.tracking if prod.tracking in ("lot", "serial") else "none",
            "is_storable": bool(prod.is_storable),
            "has_image": bool(prod.image_128),
        }

    def _cb_serialize_lookup_lot(self, lot):
        return {"id": lot.id, "name": lot.name, "product_id": lot.product_id.id}

    @http.route("/stock_barcode/get_barcode_data", type="jsonrpc", auth="user")
    def get_barcode_data(self, model, res_id=False, context=None):
        self._require_barcode_user()
        payload = self._dispatch_get_barcode_data(model, res_id=res_id, context=context)
        if payload is not None:
            return payload
        raise NotFound()

    @http.route("/stock_barcode/save_barcode_data", type="jsonrpc", auth="user")
    def save_barcode_data(self, model, res_id=False, write_field=None, write_vals=None, tz=None):
        self._require_barcode_user()
        payload = self._dispatch_save_barcode_data(
            model, res_id=res_id, write_field=write_field, write_vals=write_vals, tz=tz
        )
        if payload is not None:
            return payload
        raise NotFound()

    @http.route("/stock_barcode/get_specific_barcode_data", type="jsonrpc", auth="user")
    def get_specific_barcode_data(self, barcodes_by_model=None, fetch_quants=False):
        self._require_barcode_user()
        barcodes_by_model = barcodes_by_model or {}
        result = {}
        env = request.env
        for model_name, codes in barcodes_by_model.items():
            code_list = codes if isinstance(codes, list) else [codes]
            if model_name == "product.product":
                prods = env["product.product"].browse()
                for c in code_list:
                    prods |= env["product.product"]._cb_find_by_barcode(c)
                result["product.product"] = [self._cb_serialize_lookup_product(p) for p in prods]
                if fetch_quants and prods:
                    quants = env["stock.quant"].search([
                        ("product_id", "in", prods.ids),
                        ("location_id.usage", "in", ("internal", "transit")),
                        ("company_id", "in", env.companies.ids),
                    ])
                    result["stock.quant"] = quants._cb_serialize_quants()
            elif model_name == "stock.location":
                locs = env["stock.location"].search([("barcode", "in", code_list)])
                result["stock.location"] = [
                    {
                        "id": loc.id,
                        "name": loc.complete_name,
                        "barcode": loc.barcode or "",
                        "usage": loc.usage,
                    }
                    for loc in locs
                ]
            elif model_name == "stock.package":
                pkgs = env["stock.package"].search([("name", "in", code_list)])
                result["stock.package"] = [
                    {"id": p.id, "name": p.name} for p in pkgs
                ]
            elif model_name == "stock.lot":
                lots = env["stock.lot"].search([("name", "in", code_list)])
                result["stock.lot"] = [self._cb_serialize_lookup_lot(lot) for lot in lots]
        return result

    @http.route("/stock_barcode/get_quants", type="jsonrpc", auth="user")
    def get_quants(self, domain=None):
        self._require_barcode_user()
        quants = request.env["stock.quant"].search(domain or [], limit=300)
        return {"records": quants._cb_serialize_quants()}

    @http.route("/stock_barcode/print_inventory_commands", type="http", auth="user")
    def print_inventory_commands(self, barcode_type="barcode_commands_and_operation_types"):
        self._require_barcode_user()
        pdf_bytes = self._render_barcode_sheet_pdf(barcode_type)
        filename = f"{barcode_type}.pdf"
        headers = [
            ("Content-Type", "application/pdf"),
            ("Content-Length", str(len(pdf_bytes))),
            ("Content-Disposition", f'inline; filename="{filename}"'),
        ]
        return request.make_response(pdf_bytes, headers=headers)

    def _draw_barcode_grid_page(self, pdf, page_w, page_h, title, entries):
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(16 * mm, page_h - 18 * mm, title)
        cols, rows = 4, 7
        margin_x, margin_y = 12 * mm, 26 * mm
        cell_w = (page_w - 2 * margin_x) / cols
        cell_h = (page_h - margin_y - 12 * mm) / rows
        for idx, (code_val, label_txt) in enumerate(entries):
            if idx > 0 and idx % (cols * rows) == 0:
                pdf.showPage()
                pdf.setFont("Helvetica-Bold", 14)
                pdf.drawString(16 * mm, page_h - 18 * mm, title)
            slot = idx % (cols * rows)
            col = slot % cols
            row = slot // cols
            x0 = margin_x + col * cell_w
            y_top = page_h - margin_y - row * cell_h
            pdf.setStrokeColorRGB(0.82, 0.84, 0.86)
            pdf.rect(x0 + 2 * mm, y_top - cell_h + 2 * mm, cell_w - 4 * mm, cell_h - 4 * mm)
            pdf.setFont("Helvetica-Bold", 8)
            pdf.drawCentredString(x0 + cell_w / 2, y_top - 7 * mm, (label_txt or "")[:28])
            try:
                bc = code128.Code128(str(code_val), barHeight=14 * mm, barWidth=0.65)
                bx = x0 + max(4 * mm, (cell_w - bc.width) / 2)
                bc.drawOn(pdf, bx, y_top - 24 * mm)
            except Exception:
                pass
            pdf.setFont("Courier", 7)
            pdf.drawCentredString(x0 + cell_w / 2, y_top - 29 * mm, str(code_val)[:28])
        pdf.showPage()

    def _render_barcode_sheet_pdf(self, barcode_type):
        """Dynamically render clean-room Code128 barcode PDF sheets via ReportLab."""
        buf = io.BytesIO()
        pdf = canvas.Canvas(buf, pagesize=A4)
        page_w, page_h = A4

        def draw_grid_page(title, entries):
            self._draw_barcode_grid_page(pdf, page_w, page_h, title, entries)

        env = request.env
        companies = env.companies.ids
        if barcode_type == "locations":
            locs = env["stock.location"].search([
                ("usage", "=", "internal"),
                ("barcode", "!=", False),
                ("active", "=", True),
                ("company_id", "in", [False] + companies),
            ])
            entries = [(loc.barcode, loc.complete_name) for loc in locs] or [
                ("WH-STOCK", "No barcoded storage locations configured")
            ]
            draw_grid_page("Storage Location Barcodes", entries)
        elif barcode_type == "demo_sheet":
            prods = env["product.product"].search([("barcode", "!=", False)], limit=16)
            entries = list(OPERATIONAL_COMMANDS[:8]) + [
                (p.barcode, p.display_name) for p in prods
            ]
            draw_grid_page("Warehouse Barcode Reference Sheet", entries)
        else:
            draw_grid_page("Barcode Operational Commands", OPERATIONAL_COMMANDS)
            ptypes = env["stock.picking.type"].search([
                ("barcode", "!=", False),
                ("active", "=", True),
                ("company_id", "in", companies),
            ])
            if ptypes:
                entries = [
                    (pt.barcode, f"{pt.warehouse_id.code or ''}: {pt.name}".strip(": "))
                    for pt in ptypes
                ]
                draw_grid_page("Operation Type Barcodes", entries)

        pdf.save()
        return buf.getvalue()
