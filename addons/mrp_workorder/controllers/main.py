# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import re

from odoo import Command, fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools.safe_eval import safe_eval
from werkzeug.exceptions import abort
from werkzeug.wrappers import Response

WO_STATE_RANK = {
    "progress": 0,
    "ready": 1,
    "pending": 2,
    "waiting": 3,
    "done": 4,
    "cancel": 5,
}

MO_STATE_LABELS = {
    "draft": "Draft",
    "confirmed": "Confirmed",
    "progress": "In Progress",
    "to_close": "To Close",
    "done": "Done",
    "cancel": "Cancelled",
}


def _wc_color_index(wc_id):
    return ((int(wc_id) - 1) % 11) + 1 if wc_id else 0


def _build_code128_sheet_pdf(title, subtitle, entries):
    """Generate a clean printable barcode PDF sheet using ReportLab."""
    from reportlab.graphics.barcode import code128
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setTitle(title)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(44, h - 56, title)
    c.setFont("Helvetica", 10)
    c.drawString(44, h - 74, subtitle)
    c.line(44, h - 84, w - 44, h - 84)

    col_w = (w - 88) / 2.0
    row_h = 92
    y = h - 116
    for idx, (label, code_val, desc) in enumerate(entries):
        col = idx % 2
        if idx and col == 0:
            y -= row_h
        if y < 90:
            c.showPage()
            y = h - 80
        x = 44 + col * col_w
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x, y, str(label))
        c.setFont("Helvetica", 8.5)
        c.drawString(x, y - 13, str(desc))
        bc = code128.Code128(str(code_val), barHeight=28, barWidth=1.05)
        bc.drawOn(c, x - 4, y - 48)
        c.setFont("Courier", 9)
        c.drawString(x, y - 61, str(code_val))

    c.showPage()
    c.save()
    return buf.getvalue()


class ShopFloorController(http.Controller):
    @http.route("/mrp_workorder/rid_of_message_demo_barcodes", type="jsonrpc", auth="user")
    def rid_of_message_demo_barcodes(self):
        if not request.env.user.has_group("mrp_workorder.group_mrp_wo_shop_floor"):
            payload = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": 404, "message": "404: Not Found"},
                }
            )
            abort(Response(payload, status=404, content_type="application/json"))
        action = request.env.ref("mrp_workorder.action_mrp_display", raise_if_not_found=False)
        if action:
            raw_params = action.sudo().params or "{}"
            try:
                parsed = safe_eval(raw_params) if isinstance(raw_params, str) else dict(raw_params)
            except Exception:
                parsed = {}
            parsed["message_demo_barcodes"] = False
            action.sudo().write({"params": repr(parsed)})
        return True

    @http.route("/mrp_workorder/pdf/demo_sheet", type="http", auth="user")
    def shop_floor_demo_sheet_pdf(self):
        env = request.env
        company_ids = env.companies.ids
        entries = []
        for wc in env["mrp.workcenter"].search(
            [("company_id", "in", company_ids + [False])], limit=6
        ):
            code = wc.barcode or f"WC-{wc.id:04d}"
            entries.append(
                (f"Work Center: {wc.name}", code, "Switch directly to this work center tab")
            )
        for mo in env["mrp.production"].search(
            [("company_id", "in", company_ids), ("state", "not in", ("done", "cancel"))], limit=6
        ):
            entries.append((f"MO: {mo.name}", mo.name, mo.product_id.display_name))
        for emp in (
            env["hr.employee"].sudo().search([("company_id", "in", company_ids + [False])], limit=4)
        ):
            code = emp.barcode or f"EMP-{emp.id:04d}"
            entries.append((f"Operator: {emp.name}", code, "Switch active Shop Floor operator"))
        if not entries:
            entries = [
                ("Sample Work Center", "WC-0001", "Select work center tab"),
                ("Sample Order", "WH/MO/00001", "Filter Shop Floor by order"),
            ]
        pdf_bytes = _build_code128_sheet_pdf(
            "Shop Floor Demo Data Sheet",
            "Scan any barcode below inside Shop Floor to test kiosk navigation and execution.",
            entries,
        )
        return request.make_response(
            pdf_bytes,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", 'inline; filename="shop_floor_demo_sheet.pdf"'),
            ],
        )

    @http.route("/mrp_workorder/pdf/barcode_commands", type="http", auth="user")
    def shop_floor_barcode_commands_pdf(self):
        commands = [
            (
                "Start / Pause Operation",
                "PAUS",
                "Toggle timer on the active or first visible work order",
            ),
            ("Next Step", "NEXT", "Execute or complete the highlighted current instruction step"),
            ("Print Label", "PRPL", "Trigger label output on the active label printing step"),
            (
                "Mark Work Order Done",
                "CLWO",
                "Complete the current work order when all checks are finished",
            ),
            ("Close Manufacturing Order", "CLMO", "Close the manufacturing order directly"),
        ]
        pdf_bytes = _build_code128_sheet_pdf(
            "Shop Floor Operational Barcode Commands",
            "Scan command barcodes for hands-free workstation operation.",
            commands,
        )
        return request.make_response(
            pdf_bytes,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", 'inline; filename="shop_floor_barcode_commands.pdf"'),
            ],
        )

    def _serialize_move(self, mv, now):
        is_tracked = mv.product_id.tracking in ("lot", "serial")
        prefill = bool(mv.picking_type_prefill_shop_floor_lots)
        visible_lines = mv.move_line_ids if prefill else mv.move_line_ids.filtered("picked")
        lines_data = [
            {
                "id": ml.id,
                "location_name": ml.location_id.display_name or "",
                "lot_id": ml.lot_id.id if ml.lot_id else False,
                "lot_name": ml.lot_id.name if ml.lot_id else (ml.lot_name or ""),
                "quantity": float(ml.quantity or 0.0),
                "picked": bool(ml.picked),
                "uom_name": ml.uom_id.name or mv.uom_id.name or "Units",
            }
            for ml in visible_lines
        ]
        has_reserved_unpicked = bool(
            is_tracked
            and prefill
            and mv.move_line_ids.filtered(lambda ln: not ln.picked and ln.quantity > 0)
        )
        done_qty = (
            sum(ln["quantity"] for ln in lines_data if ln["picked"])
            if is_tracked
            else (float(mv.quantity or 0.0) if mv.picked else 0.0)
        )
        return {
            "id": mv.id,
            "check_id": mv.check_id[:1].id or False,
            "product_id": mv.product_id.id,
            "product_name": mv.product_id.display_name,
            "product_barcode": mv.product_id.barcode or "",
            "tracking": mv.product_id.tracking if is_tracked else "none",
            "is_tracked": is_tracked,
            "prefill_lots": prefill,
            "has_reserved_unpicked": has_reserved_unpicked,
            "qty_expected": float(mv.product_uom_qty or 0.0),
            "qty_done": done_qty,
            "picked": bool(mv.picked),
            "uom_name": mv.uom_id.name or "Units",
            "move_lines": lines_data,
        }

    def _serialize_step(self, chk, wo, mv_data):
        has_note = bool(chk.note and re.sub(r"<[^>]+>", "", chk.note).strip())
        has_pdf = bool(chk.worksheet_document)
        return {
            "id": chk.id,
            "name": chk.name,
            "title": chk.title or chk.name,
            "test_type": chk.test_type or "instructions",
            "quality_state": chk.quality_state,
            "is_current": wo.current_quality_check_id.id == chk.id,
            "note": chk.note or "",
            "has_info": has_note or has_pdf,
            "has_worksheet": has_pdf,
            "worksheet_url": f"/web/content/quality.check/{chk.id}/worksheet_document"
            if has_pdf
            else "",
            "has_picture": bool(chk.picture),
            "picture_url": f"/web/image/quality.check/{chk.id}/picture" if chk.picture else "",
            "result": chk.result or "",
            "measure": float(chk.measure or 0.0),
            "norm_unit": chk.norm_unit or "",
            "measure_success": chk.measure_success or "none",
            "lot_names": chk.lot_ids.mapped("name"),
            "component_id": chk.component_id.id if chk.component_id else False,
            "component_barcode": chk.component_barcode or "",
            "move": mv_data,
        }

    def _serialize_wo_card(self, wo, owner_id, now, has_uom=True):
        mo = wo.production_id
        ordered_checks = wo.check_ids.ordered_checks()
        linked_move_ids = set()
        steps_data = []
        for chk in ordered_checks:
            mv_data = False
            if chk.move_id and chk.move_id.state != "cancel":
                linked_move_ids.add(chk.move_id.id)
                mv_data = self._serialize_move(chk.move_id, now)
            steps_data.append(self._serialize_step(chk, wo, mv_data))

        # Unlinked raw moves and by-products on this WO / MO
        unlinked_raw = []
        raw_candidates = (
            wo.move_raw_ids
            if wo.move_raw_ids
            else (
                mo.move_raw_ids
                if not wo.check_ids
                else mo.move_raw_ids.filtered(lambda m: not m.operation_id)
            )
        )
        for mv in raw_candidates.filtered(
            lambda m: m.state != "cancel" and m.id not in linked_move_ids
        ):
            unlinked_raw.append(self._serialize_move(mv, now))

        unlinked_byproducts = []
        bp_candidates = mo.move_byproduct_ids.filtered(
            lambda m: (
                m.state != "cancel"
                and m.id not in linked_move_ids
                and (not m.operation_id or m.operation_id == wo.operation_id)
            )
        )
        for mv in bp_candidates:
            unlinked_byproducts.append(self._serialize_move(mv, now))

        # Compute elapsed seconds accurately (closed + live open)
        closed_sec = sum((t.duration or 0.0) * 60.0 for t in wo.time_ids if t.date_end)
        open_logs = wo.time_ids.filtered(lambda t: not t.date_end and t.date_start)
        open_sec = sum(max(0.0, (now - t.date_start).total_seconds()) for t in open_logs)
        open_count = len(open_logs)

        working_emps = [{"id": e.id, "name": e.name} for e in wo.employee_ids]
        assigned_emps = [{"id": e.id, "name": e.name} for e in wo.employee_assigned_ids]
        working_emp_ids = [e.id for e in wo.employee_ids]
        assigned_emp_ids = [e.id for e in wo.employee_assigned_ids]
        allowed_emp_ids = wo.allowed_employees.ids
        is_allowed = wo.all_employees_allowed or (bool(owner_id) and owner_id in allowed_emp_ids)
        is_owner_working = bool(owner_id and owner_id in working_emp_ids)

        prod_tracking = mo.product_tracking if mo.product_tracking in ("lot", "serial") else "none"
        has_finished_lot = bool(mo.lot_producing_ids)

        return {
            "id": wo.id,
            "name": wo.name,
            "barcode": wo.barcode or f"{mo.name}/{wo.id}",
            "state": wo.state,
            "state_rank": WO_STATE_RANK.get(wo.state, 9),
            "is_planned": bool(wo.date_start),
            "date_start": fields.Datetime.to_string(wo.date_start) if wo.date_start else "",
            "sequence": wo.sequence or 0,
            "production_id": mo.id,
            "production_name": mo.name,
            "priority": mo.priority or "0",
            "product_id": mo.product_id.id,
            "product_name": mo.product_id.display_name,
            "product_description_variants": mo.product_description_variants or "",
            "product_tracking": prod_tracking,
            "has_finished_lot": has_finished_lot,
            "finished_lots": [{"id": lt.id, "name": lt.name} for lt in mo.lot_producing_ids],
            "note": mo.note or "",
            "has_note": bool(mo.note and re.sub(r"<[^>]+>", "", mo.note).strip()),
            "qty_to_produce": float(wo.qty_to_produce or mo.product_qty or 0.0),
            "qty_produced": float(wo.qty_produced or 0.0),
            "qty_producing": float(mo.qty_producing or 0.0),
            "uom_name": (mo.uom_id.name or "Units")
            if has_uom
            else ("Unit" if (wo.qty_to_produce or 1) == 1 else "Units"),
            "workcenter_id": wo.workcenter_id.id,
            "workcenter_name": wo.workcenter_id.name,
            "workcenter_color": _wc_color_index(wo.workcenter_id.id),
            "workcenter_blocked": wo.workcenter_id.working_state == "blocked",
            "working_employees": working_emps,
            "assigned_employees": assigned_emps,
            "working_employee_ids": working_emp_ids,
            "assigned_employee_ids": assigned_emp_ids,
            "is_running": bool(working_emps),
            "is_owner_working": is_owner_working,
            "is_allowed": is_allowed,
            "all_employees_allowed": wo.all_employees_allowed,
            "elapsed_seconds": round(closed_sec + open_sec, 1),
            "open_timers_count": open_count,
            "quality_check_todo": wo.quality_check_todo,
            "quality_check_fail": wo.quality_check_fail,
            "is_last_unfinished_wo": wo.is_last_unfinished_wo,
            "auto_close": bool(mo.picking_type_auto_close),
            "can_auto_close": bool(
                wo.is_last_unfinished_wo
                and mo.picking_type_auto_close
                and (prod_tracking == "none" or has_finished_lot)
            ),
            "steps": steps_data,
            "unlinked_raw_moves": unlinked_raw,
            "unlinked_byproduct_moves": unlinked_byproducts,
        }

    def _serialize_mo_card(self, mo, owner_id, now, has_uom=True):
        wos = mo.workorder_ids.filtered(lambda w: w.state not in ("cancel", "blocked")).sorted(
            "sequence"
        )
        wo_rows = [
            {
                "id": w.id,
                "name": w.name,
                "state": w.state,
                "workcenter_id": w.workcenter_id.id,
                "workcenter_name": w.workcenter_id.name,
                "workcenter_color": _wc_color_index(w.workcenter_id.id),
                "is_done": w.state == "done",
                "is_assigned_to_owner": bool(
                    owner_id
                    and w.state != "done"
                    and (owner_id in w.employee_assigned_ids.ids or owner_id in w.employee_ids.ids)
                ),
            }
            for w in wos
        ]
        # Ad-hoc raw moves (not tied to a BOM line or WO) and by-product moves
        adhoc_raw = [
            self._serialize_move(mv, now)
            for mv in mo.move_raw_ids.filtered(
                lambda m: m.state != "cancel" and not m.bom_line_id and not m.operation_id
            )
        ]
        byproducts = [
            self._serialize_move(mv, now)
            for mv in mo.move_byproduct_ids.filtered(lambda m: m.state != "cancel")
        ]
        working_emps = [{"id": e.id, "name": e.name} for e in mo.employee_ids]
        prod_tracking = mo.product_tracking if mo.product_tracking in ("lot", "serial") else "none"
        has_finished_lot = bool(mo.lot_producing_ids)
        return {
            "id": mo.id,
            "name": mo.name,
            "origin": mo.origin or "",
            "state": mo.state,
            "state_label": MO_STATE_LABELS.get(mo.state, mo.state),
            "priority": mo.priority or "0",
            "product_id": mo.product_id.id,
            "product_name": mo.product_id.display_name,
            "product_description_variants": mo.product_description_variants or "",
            "product_tracking": prod_tracking,
            "has_finished_lot": has_finished_lot,
            "finished_lots": [{"id": lt.id, "name": lt.name} for lt in mo.lot_producing_ids],
            "note": mo.note or "",
            "has_note": bool(mo.note and re.sub(r"<[^>]+>", "", mo.note).strip()),
            "product_qty": float(mo.product_qty or 0.0),
            "qty_producing": float(mo.qty_producing or 0.0),
            "uom_name": (mo.uom_id.name or "Units")
            if has_uom
            else ("Unit" if (mo.product_qty or 1) == 1 else "Units"),
            "auto_close": bool(mo.picking_type_auto_close),
            "show_produce": bool(mo.picking_type_auto_close and not wo_rows),
            "produce_primary": bool(
                mo.state == "to_close" and (prod_tracking == "none" or has_finished_lot)
            ),
            "working_employees": working_emps,
            "is_running": bool(working_emps),
            "workorders": wo_rows,
            "adhoc_raw_moves": adhoc_raw,
            "byproduct_moves": byproducts,
            "quality_check_todo": bool(getattr(mo, "quality_check_todo", False)),
            "quality_check_fail": bool(getattr(mo, "quality_check_fail", False)),
        }

    @http.route("/mrp_workorder/shop_floor/state", type="jsonrpc", auth="user")
    def shop_floor_state(
        self,
        search_terms=None,
        mo_filters=None,
        wo_filters=None,
        configured_wc_ids=None,
        offset=0,
        limit=None,
        load_all=False,
        login=False,
    ):
        env = request.env
        Production = env["mrp.production"]
        Workorder = env["mrp.workorder"]
        Workcenter = env["mrp.workcenter"]
        Production.check_access("read")

        now = fields.Datetime.now()
        user = env.user
        has_workorders = user.has_group("mrp.group_mrp_routings")
        has_timer = user.has_group("mrp_workorder.group_mrp_wo_tablet_timer")
        has_byproducts = user.has_group("mrp.group_mrp_byproducts")
        has_lots = user.has_group("stock.group_production_lot")
        has_uom = user.has_group("uom.group_uom")
        is_regular_user = user.has_group("base.group_user_regular")
        card_limit = Workorder.get_shopfloor_limit()

        # Check demo banner flag on action_mrp_display
        show_demo_banner = False
        action_rec = env.ref("mrp_workorder.action_mrp_display", raise_if_not_found=False)
        if action_rec and action_rec.sudo().params:
            try:
                p = (
                    safe_eval(action_rec.sudo().params)
                    if isinstance(action_rec.sudo().params, str)
                    else action_rec.sudo().params
                )
                show_demo_banner = bool(p.get("message_demo_barcodes"))
            except Exception:
                show_demo_banner = False

        employees_data = env["hr.employee"].get_all_employees(login=bool(login))
        owner_id = employees_data["admin"]["id"] if employees_data.get("admin") else False

        # All company workcenters
        all_wcs = Workcenter.search(
            [("company_id", "in", env.companies.ids + [False])],
            order="sequence asc, id asc",
        )
        valid_wc_ids = set(all_wcs.ids)
        configured_ids = [int(x) for x in (configured_wc_ids or []) if int(x) in valid_wc_ids]

        # Build MO search domain
        mo_domain = [
            ("company_id", "in", env.companies.ids),
            ("state", "in", ("confirmed", "progress", "to_close")),
        ]
        mo_filters = mo_filters or {}
        if mo_filters.get("ready") and not mo_filters.get("pending"):
            mo_domain.append(("reservation_state", "=", "assigned"))
        elif mo_filters.get("pending") and not mo_filters.get("ready"):
            mo_domain.append(("reservation_state", "=", "waiting"))
        elif mo_filters.get("ready") and mo_filters.get("pending"):
            mo_domain.append(("reservation_state", "in", ("assigned", "waiting")))

        if mo_filters.get("this_station") and has_workorders and configured_ids:
            mo_domain += [
                "|",
                ("workorder_ids", "=", False),
                ("workorder_ids.workcenter_id", "in", configured_ids),
            ]

        for term in search_terms or []:
            q = (term.get("value") or "").strip() if isinstance(term, dict) else str(term).strip()
            field_kind = term.get("field", "all") if isinstance(term, dict) else "all"
            if not q:
                continue
            if field_kind == "mo":
                mo_domain += ["|", ("name", "ilike", q), ("origin", "ilike", q)]
            elif field_kind == "product":
                mo_domain.append(("product_id", "ilike", q))
            elif field_kind == "variant":
                mo_domain.append(("product_description_variants", "ilike", q))
            elif field_kind == "component":
                mo_domain.append(("move_raw_ids.product_id", "ilike", q))
            elif field_kind == "workcenter":
                mo_domain.append(("workorder_ids.workcenter_id", "ilike", q))
            elif field_kind == "origin":
                mo_domain.append(("origin", "ilike", q))
            elif field_kind == "picking_type":
                mo_domain.append(("picking_type_id", "ilike", q))
            else:
                mo_domain += [
                    "|",
                    "|",
                    "|",
                    "|",
                    ("name", "ilike", q),
                    ("origin", "ilike", q),
                    ("product_id", "ilike", q),
                    ("move_raw_ids.product_id", "ilike", q),
                    ("workorder_ids.workcenter_id", "ilike", q),
                ]

        total_mo_count = Production.search_count(mo_domain)
        eff_limit = None if load_all else int(limit or card_limit)
        eff_offset = 0 if load_all else max(0, int(offset or 0))
        # R1 Overview sorting: priority desc, state desc, date_start asc, id asc, name asc
        mos = Production.search(
            mo_domain,
            order="priority desc, state desc, date_start asc, id asc, name asc",
            offset=eff_offset,
            limit=eff_limit,
        )

        # Build WO state filter (default: ready + progress)
        wo_filters = (
            wo_filters
            if wo_filters is not None
            else {"ready": True, "progress": True, "blocked": False}
        )
        active_wo_states = []
        if wo_filters.get("ready"):
            active_wo_states.append("ready")
        if wo_filters.get("progress"):
            active_wo_states.append("progress")
        if wo_filters.get("blocked"):
            active_wo_states.extend(["pending", "waiting", "blocked"])
        if not active_wo_states:
            active_wo_states = ["ready", "progress", "pending", "waiting", "blocked"]

        loaded_wos = mos.mapped("workorder_ids").filtered(
            lambda w: w.state != "cancel" and w.state != "done" and w.state in active_wo_states
        )
        # R1 WO sorting: is_planned desc, state rank asc, date_start asc, sequence asc, id asc
        sorted_wos = sorted(
            loaded_wos,
            key=lambda w: (
                0 if w.date_start else 1,
                WO_STATE_RANK.get(w.state, 9),
                fields.Datetime.to_string(w.date_start) if w.date_start else "9999-12-31 23:59:59",
                w.sequence or 0,
                w.id,
            ),
        )

        wo_cards = [
            self._serialize_wo_card(wo, owner_id, now, has_uom=has_uom) for wo in sorted_wos
        ]
        mo_cards = [self._serialize_mo_card(mo, owner_id, now, has_uom=has_uom) for mo in mos]

        # Counts per workcenter and My WO (R2)
        wc_counts = {}
        my_wo_count = 0
        for wc_card in wo_cards:
            wcid = wc_card["workcenter_id"]
            wc_counts[wcid] = wc_counts.get(wcid, 0) + 1
            if owner_id and (
                owner_id in wc_card["assigned_employee_ids"]
                or owner_id in wc_card["working_employee_ids"]
            ):
                my_wo_count += 1

        workcenters_data = [
            {
                "id": wc.id,
                "name": wc.name,
                "code": wc.code or "",
                "barcode": wc.barcode or "",
                "working_state": wc.working_state or "normal",
                "is_blocked": wc.working_state == "blocked",
                "color": _wc_color_index(wc.id),
                "count": wc_counts.get(wc.id, 0),
            }
            for wc in all_wcs
        ]

        return {
            "config": {
                "has_workorders": has_workorders,
                "has_timer": has_timer,
                "has_byproducts": has_byproducts,
                "has_lots": has_lots,
                "has_uom": has_uom,
                "is_regular_user": is_regular_user,
                "is_hr_officer": employees_data.get("is_hr_officer", False),
                "card_limit": card_limit,
                "total_mo_count": total_mo_count,
                "loaded_mo_count": len(mo_cards),
                "offset": eff_offset,
                "load_all": bool(load_all),
                "show_demo_banner": show_demo_banner,
                "can_load_samples": Production.can_load_samples(),
                "db_name": env.cr.dbname,
                "user_id": user.id,
                "my_wo_count": my_wo_count,
                "server_now": fields.Datetime.to_string(now),
            },
            "employees": employees_data,
            "workcenters": workcenters_data,
            "mo_cards": mo_cards,
            "wo_cards": wo_cards,
        }

    @http.route("/mrp_workorder/shop_floor/action", type="jsonrpc", auth="user")
    def shop_floor_action(self, action_name, payload=None):
        env = request.env
        data = payload or {}
        Workorder = env["mrp.workorder"].with_context(mrp_display=True)
        Production = env["mrp.production"].with_context(mrp_display=True)
        Check = env["quality.check"]
        Move = env["stock.move"]
        MoveLine = env["stock.move.line"]

        if action_name == "toggle_start_pause":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            if not wo:
                raise UserError(env._("Work order not found."))
            owner_id = env["hr.employee"]._get_sf_session_owner_id()
            if owner_id and owner_id in wo.employee_ids.ids:
                wo.stop_employee([owner_id])
                return {"status": "paused"}
            wo.button_start()
            return {"status": "started"}

        if action_name == "ensure_started":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            if wo:
                owner_id = env["hr.employee"]._get_sf_session_owner_id()
                if not owner_id or owner_id not in wo.employee_ids.ids:
                    wo.button_start()
            return {"status": "ok"}

        if action_name == "step_pass":
            chk = Check.browse(int(data["check_id"])).exists()
            if not chk:
                raise UserError(env._("Instruction step not found."))
            if chk.workorder_id:
                owner_id = env["hr.employee"]._get_sf_session_owner_id()
                if owner_id and owner_id not in chk.workorder_id.employee_ids.ids:
                    chk.workorder_id.with_context(mrp_display=True).button_start()
            chk.action_next()
            return {"status": "passed"}

        if action_name == "step_undo":
            chk = Check.browse(int(data["check_id"])).exists()
            if chk:
                if chk.move_id:
                    chk.move_id.action_undo()
                else:
                    chk.action_undo()
            return {"status": "undone"}

        if action_name == "step_upload_picture":
            chk = Check.browse(int(data["check_id"])).exists()
            if not chk:
                raise UserError(env._("Step not found."))
            img_b64 = data.get("picture") or ""
            if "," in img_b64:
                img_b64 = img_b64.split(",", 1)[1]
            chk.write({"picture": img_b64})
            if chk.workorder_id:
                owner_id = env["hr.employee"]._get_sf_session_owner_id()
                if owner_id and owner_id not in chk.workorder_id.employee_ids.ids:
                    chk.workorder_id.with_context(mrp_display=True).button_start()
            chk.action_next()
            return {"status": "uploaded"}

        if action_name == "step_print":
            chk = Check.browse(int(data["check_id"])).exists()
            if not chk:
                raise UserError(env._("Step not found."))
            res_action = chk.action_print()
            return {
                "status": "printed",
                "action": res_action if isinstance(res_action, dict) else False,
            }

        if action_name == "register_production_info":
            mo = Production.browse(int(data["production_id"])).exists()
            wo = (
                Workorder.browse(int(data["workorder_id"])).exists()
                if data.get("workorder_id")
                else False
            )
            if not mo:
                raise UserError(env._("Manufacturing order not found."))
            tracking = mo.product_tracking if mo.product_tracking in ("lot", "serial") else "none"
            if tracking == "serial" and mo.product_qty > 1:
                bulk_action = mo.with_context(from_shop_floor=True).action_generate_serial(
                    workorder=wo
                )
                return {"bulk_serial_action": bulk_action}
            available_lots = env["stock.lot"].search(
                [
                    ("product_id", "=", mo.product_id.id),
                    ("company_id", "in", [mo.company_id.id, False]),
                ],
                order="id desc",
                limit=50,
            )
            return {
                "production_id": mo.id,
                "workorder_id": wo.id if wo else False,
                "product_name": mo.product_id.display_name,
                "tracking": tracking,
                "qty_produced": float(wo.qty_produced if wo else mo.qty_producing or 0.0),
                "qty_target": float(wo.qty_to_produce if wo else mo.product_qty or 0.0),
                "uom_name": mo.uom_id.name or "Units",
                "readonly_qty": tracking == "serial" and mo.product_qty <= 1,
                "lot_ids": [{"id": lt.id, "name": lt.name} for lt in mo.lot_producing_ids],
                "available_lots": [{"id": lt.id, "name": lt.name} for lt in available_lots],
            }

        if action_name == "register_production_generate_lot":
            mo = Production.browse(int(data["production_id"])).exists()
            wo = (
                Workorder.browse(int(data["workorder_id"])).exists()
                if data.get("workorder_id")
                else False
            )
            if not mo:
                raise UserError(env._("Manufacturing order not found."))
            lot_vals = mo._prepare_stock_lot_values()
            lot = env["stock.lot"].create(lot_vals)
            mo.lot_producing_ids = [Command.link(lot.id)]
            if mo.product_tracking == "serial" and mo.product_qty == 1:
                mo.qty_producing = 1.0
                if wo:
                    wo.qty_produced = 1.0
            return {
                "lot_ids": [{"id": lt.id, "name": lt.name} for lt in mo.lot_producing_ids],
                "qty_produced": float(wo.qty_produced if wo else mo.qty_producing or 0.0),
            }

        if action_name == "register_production_clear_lot":
            mo = Production.browse(int(data["production_id"])).exists()
            wo = (
                Workorder.browse(int(data["workorder_id"])).exists()
                if data.get("workorder_id")
                else False
            )
            if mo:
                mo.action_clear_lot_producing_ids()
                if wo:
                    wo.qty_produced = 0.0
            return {"lot_ids": [], "qty_produced": 0.0}

        if action_name == "register_production_validate":
            mo = Production.browse(int(data["production_id"])).exists()
            wo = (
                Workorder.browse(int(data["workorder_id"])).exists()
                if data.get("workorder_id")
                else False
            )
            if not mo:
                raise UserError(env._("Manufacturing order not found."))
            qty = float(data.get("qty_produced") or 0.0)
            lot_ids = [int(x) for x in (data.get("lot_ids") or []) if x]
            lot_name_new = (data.get("new_lot_name") or "").strip()
            if lot_name_new:
                existing = env["stock.lot"].search(
                    [("name", "=", lot_name_new), ("product_id", "=", mo.product_id.id)], limit=1
                )
                if not existing:
                    existing = env["stock.lot"].create(
                        {
                            "name": lot_name_new,
                            "product_id": mo.product_id.id,
                            "company_id": mo.company_id.id,
                        }
                    )
                if existing.id not in lot_ids:
                    lot_ids.append(existing.id)
            if lot_ids:
                mo.lot_producing_ids = [Command.set(lot_ids)]
            if wo:
                owner_id = env["hr.employee"]._get_sf_session_owner_id()
                if owner_id and owner_id not in wo.employee_ids.ids:
                    wo.button_start()
                wo.qty_produced = qty or (
                    1.0 if mo.product_tracking == "serial" else mo.product_qty
                )
                wo.set_qty_producing()
            else:
                mo.qty_producing = qty or mo.product_qty
            return {"status": "validated"}

        if action_name == "list_quants_for_move":
            mv = Move.browse(int(data["move_id"])).exists()
            if not mv:
                raise UserError(env._("Component move not found."))
            quants = env["stock.quant"].search(
                [
                    ("product_id", "=", mv.product_id.id),
                    ("location_id", "child_of", mv.location_id.id),
                    ("quantity", ">", 0),
                ],
                order="quantity desc, id asc",
                limit=80,
            )
            return {
                "move_id": mv.id,
                "product_name": mv.product_id.display_name,
                "tracking": mv.product_id.tracking,
                "uom_name": mv.uom_id.name or "Units",
                "quants": [
                    {
                        "id": q.id,
                        "location_name": q.location_id.display_name,
                        "lot_id": q.lot_id.id if q.lot_id else False,
                        "lot_name": q.lot_id.name if q.lot_id else "",
                        "quantity": float(q.quantity or 0.0),
                    }
                    for q in quants
                ],
            }

        if action_name == "move_add_from_quant":
            mv = Move.browse(int(data["move_id"])).exists()
            if not mv:
                raise UserError(env._("Component move not found."))
            wo = (
                Workorder.browse(int(data["workorder_id"])).exists()
                if data.get("workorder_id")
                else False
            )
            if wo:
                owner_id = env["hr.employee"]._get_sf_session_owner_id()
                if owner_id and owner_id not in wo.employee_ids.ids:
                    wo.button_start()
            mv.action_add_from_quant(int(data["quant_id"]))
            return {"status": "added"}

        if action_name == "move_scan_lot":
            mv = Move.browse(int(data["move_id"])).exists()
            if not mv:
                raise UserError(env._("Component move not found."))
            res = mv.get_quant_from_barcode(data.get("barcode") or "")
            return {"status": "scanned", **res}

        if action_name == "move_pass":
            mv = Move.browse(int(data["move_id"])).exists()
            if mv:
                mv.action_pass()
            return {"status": "passed"}

        if action_name == "move_undo":
            mv = Move.browse(int(data["move_id"])).exists()
            if mv:
                mv.action_undo()
            return {"status": "undone"}

        if action_name == "move_set_quantity":
            mv = Move.browse(int(data["move_id"])).exists()
            if not mv:
                raise UserError(env._("Component move not found."))
            qty = max(0.0, float(data.get("quantity") or 0.0))
            mv.write({"quantity": qty, "picked": True})
            if mv.move_line_ids:
                mv.move_line_ids.write({"picked": True})
            pending = mv.check_id.filtered(lambda c: c.quality_state == "none")
            if pending:
                pending.action_next()
            return {"status": "updated"}

        if action_name == "move_line_apply":
            ml = MoveLine.browse(int(data["move_line_id"])).exists()
            if not ml:
                raise UserError(env._("Component line not found."))
            ml.action_apply_from_shop_floor(quantity=float(data.get("quantity") or 0.0))
            return {"status": "updated"}

        if action_name == "move_line_remove":
            ml = MoveLine.browse(int(data["move_line_id"])).exists()
            if ml:
                ml.action_remove_from_shop_floor()
            return {"status": "removed"}

        if action_name == "get_employee_duration":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            emp_id = int(data["employee_id"])
            closed_m, open_m = wo.get_employee_duration(emp_id)
            return {
                "total_minutes": closed_m + open_m,
                "closed_minutes": closed_m,
                "open_minutes": open_m,
            }

        if action_name == "set_employee_duration":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            emp_id = int(data["employee_id"])
            wo.set_employee_duration(emp_id, float(data.get("minutes") or 0.0))
            return {"status": "updated"}

        if action_name == "move_workorder_workcenter":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            wc_id = int(data["workcenter_id"])
            if wo:
                wo.write({"workcenter_id": wc_id})
            return {"status": "moved"}

        if action_name == "finish_workorder":
            wo = Workorder.browse(int(data["workorder_id"])).exists()
            if not wo:
                raise UserError(env._("Work order not found."))
            res = wo.do_finish()
            if isinstance(res, dict):
                return {"action": res}
            # Auto-close parent MO if last unfinished WO and auto_close_production is enabled
            mo = wo.production_id
            if (
                data.get("close_mo")
                and mo
                and mo.picking_type_auto_close
                and mo.state not in ("done", "cancel")
            ):
                if not mo.qty_producing:
                    mo.qty_producing = wo.qty_produced or mo.product_qty
                close_res = mo.button_mark_done()
                if isinstance(close_res, dict) and (
                    close_res.get("target") == "new" or close_res.get("type") == "ir.actions.report"
                ):
                    return {"action": close_res}
            return {"status": "done"}

        if action_name == "produce_mo":
            mo = Production.browse(int(data["production_id"])).exists()
            if not mo:
                raise UserError(env._("Manufacturing order not found."))
            if not mo.qty_producing:
                mo.qty_producing = mo.product_qty
            res = mo.button_mark_done()
            if isinstance(res, dict) and (
                res.get("target") == "new" or res.get("type") == "ir.actions.report"
            ):
                return {"action": res}
            return {"status": "done"}

        if action_name == "save_mo_note":
            mo = Production.browse(int(data["production_id"])).exists()
            if mo:
                mo.write({"note": data.get("note") or ""})
            return {"status": "saved"}

        if action_name == "unblock_workcenter":
            wc = env["mrp.workcenter"].browse(int(data["workcenter_id"])).exists()
            if wc:
                wc.unblock()
            return {"status": "unblocked"}

        if action_name == "load_samples":
            res = Production.action_load_samples()
            return {"status": "loaded", **res}

        if action_name == "resolve_barcode":
            code = (data.get("barcode") or "").strip()
            if not code:
                return {"match": "none"}
            upper = code.upper()
            if upper in self._supported_barcode_commands():
                return {"match": "command", "command": upper}
            if upper.startswith(("OBT", "OCD")):
                return {"match": "command", "command": upper}
            mo = Production.search(
                [("name", "=", code), ("company_id", "in", env.companies.ids)], limit=1
            )
            if mo:
                return {"match": "mo", "production_id": mo.id, "production_name": mo.name}
            wo = Workorder.search([("barcode", "=", code)], limit=1)
            if wo:
                return {"match": "wo", "workorder_id": wo.id, "workcenter_id": wo.workcenter_id.id}
            emp_id = env["mrp.workcenter"].get_employee_barcode(code)
            if emp_id:
                emp = env["hr.employee"].sudo().browse(emp_id)
                return {
                    "match": "employee",
                    "employee_id": emp.id,
                    "name": emp.name,
                    "has_pin": bool(emp.pin),
                }
            wc = env["mrp.workcenter"].search(
                [("barcode", "=", code), ("company_id", "in", env.companies.ids + [False])], limit=1
            )
            if wc:
                return {"match": "workcenter", "workcenter_id": wc.id, "name": wc.name}
            prod = env["product.product"].search([("barcode", "=", code)], limit=1)
            if prod:
                return {"match": "product", "product_id": prod.id, "name": prod.display_name}
            return {"match": "none"}

        return self._dispatch_extra_action(action_name, data)

    def _supported_barcode_commands(self):
        return ("PAUS", "NEXT", "PRPL", "CLWO", "CLMO")

    def _dispatch_extra_action(self, action_name, data):
        raise UserError(request.env._("Unknown Shop Floor action: %s", action_name))
