# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import UTC, datetime, timedelta

from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import Response, request
from odoo.http.session import logout
from odoo.tools import consteq
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from werkzeug.exceptions import NotFound

ALLOWED_HOST_DOMAIN_RULES = {
    ("department_id", "="),
    ("display_name", "ilike"),
}


class FrontdeskKioskController(http.Controller):
    def _get_station_by_permanent_token(self, frontdesk_id, token):
        station = request.env["frontdesk.frontdesk"].sudo().browse(frontdesk_id).exists()
        if (
            not station
            or not station.active
            or not token
            or not consteq(station.access_token, token)
        ):
            raise NotFound()
        return station

    def _verify_mobile_token(self, station, token):
        if not token or len(token) <= 64 or not station.self_check_in:
            return False
        provided_hmac = token[:64]
        raw_ts = token[64:]
        try:
            issued = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            if issued.tzinfo is None:
                issued = issued.replace(tzinfo=UTC)
        except ValueError:
            return False
        now = datetime.now(UTC)
        age = (now - issued).total_seconds()
        if age < -60 or age > 3600:
            return False
        today = fields.Date.today()
        yesterday = today - timedelta(days=1)
        return consteq(station._get_tmp_code(today), provided_hmac) or consteq(
            station._get_tmp_code(yesterday), provided_hmac
        )

    def _resolve_station_any_token(self, frontdesk_id, token):
        station = request.env["frontdesk.frontdesk"].sudo().browse(frontdesk_id).exists()
        if not station or not station.active or not token:
            raise NotFound()
        if consteq(station.access_token, token):
            return station, False
        if self._verify_mobile_token(station, token):
            return station, True
        raise NotFound()

    def _eligible_hosts_domain(self, station):
        domain = [
            ("company_id", "=", station.company_id.id),
            ("active", "=", True),
            "|",
            ("work_email", "!=", False),
            ("work_phone", "!=", False),
        ]
        if station.host_ids:
            domain.append(("id", "in", station.host_ids.ids))
        return domain

    def _validate_host_search_domain(self, extra_domain):
        if not extra_domain:
            return []
        if not isinstance(extra_domain, list):
            raise UserError(_("Unsupported host filter format."))
        validated = []
        for item in extra_domain:
            if item in ("&",):
                continue
            if not isinstance(item, (list, tuple)) or len(item) != 3:
                raise UserError(_("Unsupported host filter clause."))
            field_name, operator, value = item
            if (field_name, operator) not in ALLOWED_HOST_DOMAIN_RULES:
                raise UserError(
                    _(
                        "Unsupported host filter: field '%(field)s' with "
                        "operator '%(op)s' is not permitted.",
                        field=field_name,
                        op=operator,
                    )
                )
            validated.append((field_name, operator, value))
        return validated

    @http.route(
        "/kiosk/<int:frontdesk_id>/<string:token>", type="http", auth="public", website=False
    )
    def kiosk_desktop_page(self, frontdesk_id, token, lang=None, **kwargs):
        station = self._get_station_by_permanent_token(frontdesk_id, token)
        if request.session.uid and not request.env.user._is_public():
            logout(request.session, keep_db=True)
        env = request.env
        installed = {code for code, _name in env["res.lang"].sudo().get_installed()}
        active_lang = lang if lang in installed else (env.lang or "en_US")
        payload = station.with_context(lang=active_lang)._get_frontdesk_data()
        payload.update(
            {
                "token": token,
                "is_mobile_kiosk": False,
                "kiosk_id": station.id,
            }
        )
        return request.render(
            "frontdesk.kiosk_page",
            {
                "station": station,
                "kiosk_data": payload,
                "page_lang": active_lang,
                "body_class": "bg-900 o_dark" if station.theme == "dark" else "o_light",
            },
        )

    @http.route("/kiosk/<int:frontdesk_id>/mobile/<string:token>", type="http", auth="public")
    def kiosk_mobile_page(self, frontdesk_id, token, lang=None, **kwargs):
        station = request.env["frontdesk.frontdesk"].sudo().browse(frontdesk_id).exists()
        if not station or not station.active:
            raise NotFound()
        if not self._verify_mobile_token(station, token):
            return request.render(
                "frontdesk.qr_expired",
                {
                    "station": station,
                    "body_class": "bg-900 o_dark" if station.theme == "dark" else "o_light",
                },
            )
        installed = {code for code, _name in request.env["res.lang"].sudo().get_installed()}
        active_lang = lang if lang in installed else (request.env.lang or "en_US")
        payload = station.with_context(lang=active_lang)._get_frontdesk_data()
        payload.update(
            {
                "token": token,
                "is_mobile_kiosk": True,
                "kiosk_id": station.id,
            }
        )
        return request.render(
            "frontdesk.kiosk_page",
            {
                "station": station,
                "kiosk_data": payload,
                "page_lang": active_lang,
                "body_class": "bg-900 o_dark" if station.theme == "dark" else "o_light",
            },
        )

    @http.route(
        "/kiosk/<int:frontdesk_id>/get_tmp_code/<string:token>", type="jsonrpc", auth="public"
    )
    def get_tmp_code(self, frontdesk_id, token):
        station = self._get_station_by_permanent_token(frontdesk_id, token)
        if not station.self_check_in:
            return ["", ""]
        ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return [station._get_tmp_code(), ts]

    @http.route("/frontdesk/<int:frontdesk_id>/<string:token>/qr", type="http", auth="public")
    def kiosk_qr_image(self, frontdesk_id, token, value="", width=200, height=200, **kwargs):
        station = self._get_station_by_permanent_token(frontdesk_id, token)
        if not station.self_check_in:
            raise NotFound()
        target_url = value or station.kiosk_url
        size = max(80, min(int(width), int(height), 512))
        qr_widget = QrCodeWidget(target_url, barBorder=1)
        x0, y0, x1, y1 = qr_widget.getBounds()
        qr_w = max(x1 - x0, 1.0)
        qr_h = max(y1 - y0, 1.0)
        drawing = Drawing(size, size)
        drawing.add(Rect(0, 0, size, size, fillColor=colors.white, strokeColor=None))
        inner = Drawing(size, size, transform=[size / qr_w, 0, 0, size / qr_h, 0, 0])
        inner.add(qr_widget)
        drawing.add(inner)
        svg_str = renderSVG.drawToString(drawing)
        return Response(
            svg_str.encode("utf-8"),
            headers=[("Content-Type", "image/svg+xml"), ("Cache-Control", "no-store")],
        )

    @http.route(
        "/frontdesk/<int:frontdesk_id>/<string:token>/get_frontdesk_data",
        type="jsonrpc",
        auth="public",
    )
    def get_frontdesk_data(self, frontdesk_id, token, lang=None):
        station, is_mobile = self._resolve_station_any_token(frontdesk_id, token)
        ctx_station = station.with_context(lang=lang) if lang else station
        data = ctx_station._get_frontdesk_data()
        data["is_mobile_kiosk"] = is_mobile
        return data

    @http.route("/frontdesk/<int:frontdesk_id>/background", type="http", auth="public")
    def kiosk_background(self, frontdesk_id):
        station = request.env["frontdesk.frontdesk"].sudo().browse(frontdesk_id).exists()
        if not station or not station.active or not station.image:
            raise NotFound()
        return request.env["ir.binary"]._get_image_stream_from(station, "image").get_response()

    @http.route(
        "/frontdesk/<int:frontdesk_id>/<string:token>/hosts_infos",
        type="jsonrpc",
        auth="public",
    )
    def hosts_infos(self, frontdesk_id, token, domain=None, limit=16, offset=0):
        station, _is_mobile = self._resolve_station_any_token(frontdesk_id, token)
        extra = self._validate_host_search_domain(domain)
        full_domain = self._eligible_hosts_domain(station) + extra
        Employee = request.env["hr.employee"].sudo()
        total = Employee.search_count(full_domain)
        employees = Employee.search(
            full_domain, order="name asc, id asc", limit=limit, offset=offset
        )
        hosts = [
            {
                "id": emp.id,
                "name": emp.name,
                "job_title": emp.job_title or "",
                "department_id": emp.department_id.id if emp.department_id else False,
                "department_name": emp.department_id.name if emp.department_id else "",
                "has_avatar": bool(emp.image_128),
                "avatar_url": (
                    f"/frontdesk/{station.id}/{token}/host_avatar/{emp.id}"
                    if emp.image_128
                    else ""
                ),
            }
            for emp in employees
        ]
        return {"hosts": hosts, "count": total}

    @http.route(
        "/frontdesk/<int:frontdesk_id>/<string:token>/host_avatar/<int:host_id>",
        type="http",
        auth="public",
    )
    def host_avatar(self, frontdesk_id, token, host_id):
        station, _is_mobile = self._resolve_station_any_token(frontdesk_id, token)
        emp = (
            request.env["hr.employee"]
            .sudo()
            .search(self._eligible_hosts_domain(station) + [("id", "=", host_id)], limit=1)
        )
        if not emp or not emp.image_128:
            raise NotFound()
        return request.env["ir.binary"]._get_image_stream_from(emp, "avatar_128").get_response()

    @http.route(
        "/frontdesk/<int:frontdesk_id>/<string:token>/get_departments",
        type="jsonrpc",
        auth="public",
    )
    def get_departments(self, frontdesk_id, token):
        station, _is_mobile = self._resolve_station_any_token(frontdesk_id, token)
        base_domain = self._eligible_hosts_domain(station)
        employees = request.env["hr.employee"].sudo().search(base_domain)
        counts = {}
        for emp in employees:
            if emp.department_id:
                did = emp.department_id.id
                if did not in counts:
                    counts[did] = {"id": did, "name": emp.department_id.name, "count": 0}
                counts[did]["count"] += 1
        dept_list = sorted(counts.values(), key=lambda d: d["name"].lower())
        return {"departments": dept_list, "total": len(employees)}

    @http.route(
        "/frontdesk/<int:frontdesk_id>/<string:token>/prepare_visitor_data",
        type="jsonrpc",
        auth="public",
    )
    def prepare_visitor_data(
        self,
        frontdesk_id,
        token,
        name="",
        phone="",
        email="",
        company="",
        host_id=False,
    ):
        station, _is_mobile = self._resolve_station_any_token(frontdesk_id, token)
        clean_name = (name or "").strip()
        if not clean_name:
            raise UserError(_("Visitor name is required."))
        resolved_host_id = False
        if host_id and station.host_selection:
            eligible = (
                request.env["hr.employee"]
                .sudo()
                .search(self._eligible_hosts_domain(station) + [("id", "=", int(host_id))], limit=1)
            )
            if eligible:
                resolved_host_id = eligible.id
        visitor = (
            request.env["frontdesk.visitor"]
            .sudo()
            .create(
                {
                    "name": clean_name,
                    "phone": (phone or "").strip() or False,
                    "email": (email or "").strip() or False,
                    "company": (company or "").strip() or False,
                    "station_id": station.id,
                    "host_id": resolved_host_id,
                    "company_id": station.company_id.id,
                    "state": "checked_in",
                }
            )
        )
        return {
            "visitor_id": visitor.id,
            "host_name": visitor._get_host_name(),
        }
