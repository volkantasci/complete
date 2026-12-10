# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import re
from urllib.parse import urlencode

from odoo import _, http
from odoo.addons.documents.controllers.documents import (
    CompleteDocumentsController,
    _to_raw_bytes,
)
from odoo.exceptions import UserError
from odoo.http import request
from werkzeug.exceptions import Forbidden, NotFound

_OSHEET_MIME = "application/o-spreadsheet"
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_SHEET_HANDLERS = ("spreadsheet", "frozen_spreadsheet")
_OSHEET_NAME_RE = re.compile(r"\.osheet(?:\s*\(\d+\))?\.json$", re.IGNORECASE)
_MIN_TOKEN_LEN = 24
_IMMUTABLE_CACHE = "public, max-age=31536000, immutable"


def _resize_thumbnail_bytes(raw: bytes, width: int, height: int) -> bytes:
    if width <= 0 or height <= 0:
        return raw
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(raw)) as img:
            fitted = ImageOps.fit(img.convert("RGB"), (min(width, 1024), min(height, 1024)))
            buf = io.BytesIO()
            fitted.save(buf, format="JPEG", quality=85)
            return buf.getvalue()
    except Exception:
        return raw


def _query_suffix(extra: dict | None = None) -> str:
    params = dict(request.httprequest.args.items())
    if extra:
        params.update({k: v for k, v in extra.items() if v is not None and v != ""})
    encoded = urlencode(params)
    return f"?{encoded}" if encoded else ""


class DocumentsSpreadsheetRoutes(CompleteDocumentsController):
    def _is_internal_visitor(self) -> bool:
        usr = request.env.user
        return bool(usr and not usr._is_public() and usr.has_group("base.group_user"))

    def _redirect_token_url(self, access_token: str, subpath: str = ""):
        if not access_token or len(access_token) < _MIN_TOKEN_LEN:
            raise NotFound()
        if not self._is_internal_visitor():
            target = f"/documents/{access_token}{_query_suffix()}"
            return request.redirect(target, code=307)
        doc = request.env["documents.document"]._from_access_token(access_token)
        if not doc or doc.handler not in _SHEET_HANDLERS:
            raise NotFound()
        perm = doc.with_user(request.env.user).user_permission
        if perm == "none" and doc.access_via_link == "none":
            raise Forbidden()
        prefix = f"/odoo/{subpath.strip('/')}" if subpath else "/odoo"
        suffix = _query_suffix({"access_token": access_token})
        return request.redirect(f"{prefix}/spreadsheet/{doc.id}{suffix}", code=307)

    @http.route(
        [
            "/odoo/spreadsheet/<string(minlength=24):access_token>",
            "/odoo/<path:subpath>/spreadsheet/<string(minlength=24):access_token>",
        ],
        type="http",
        auth="public",
        website=False,
    )
    def route_spreadsheet_by_token(self, access_token: str, subpath: str = "", **kwargs):
        return self._redirect_token_url(access_token, subpath=subpath)

    @http.route(
        [
            "/documents/display_thumbnail/<string:access_token>",
            "/documents/display_thumbnail/<string:access_token>/<int:width>x<int:height>",
        ],
        type="http",
        auth="public",
        readonly=True,
    )
    def documents_display_thumbnail(
        self, access_token: str, width: int = 0, height: int = 0, unique: str | None = None, **kw
    ):
        doc = self._resolve_document(access_token, require_edit=False)
        att_env = request.env["ir.attachment"].sudo()
        thumb = att_env.search(
            [
                ("res_field", "=", "display_thumbnail"),
                ("res_model", "=", "documents.document"),
                ("res_id", "=", doc.id),
                ("create_uid", "=", request.env.uid),
            ],
            order="write_date desc, id desc",
            limit=1,
        )
        if not thumb and doc.handler == "frozen_spreadsheet":
            thumb = att_env.search(
                [
                    ("res_field", "=", "display_thumbnail"),
                    ("res_model", "=", "documents.document"),
                    ("res_id", "=", doc.id),
                ],
                order="write_date desc, id desc",
                limit=1,
            )
        raw = _to_raw_bytes(thumb.raw) if thumb and thumb.raw else _to_raw_bytes(doc.thumbnail)
        if not raw:
            raise NotFound()
        mimetype = (thumb.mimetype if thumb else "") or "image/jpeg"
        if width and height:
            raw = _resize_thumbnail_bytes(raw, width, height)
            mimetype = "image/jpeg"
        cache_hdr = _IMMUTABLE_CACHE if unique else "private, max-age=300"
        return request.make_response(
            raw,
            headers=[
                ("Content-Type", mimetype),
                ("Content-Length", str(len(raw))),
                ("Cache-Control", cache_hdr),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )

    @http.route("/documents/<string:access_token>", type="http", auth="public", website=True)
    def documents_public_share(self, access_token: str, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        if doc.handler in _SHEET_HANDLERS:
            if not doc.active:
                raise NotFound()
            session_info = request.env["ir.http"].get_frontend_session_info()
            return request.render(
                "spreadsheet.public_spreadsheet_layout",
                {
                    "session_info": session_info,
                    "spreadsheet_name": doc.name,
                    "spreadsheet_icon_src": "/spreadsheet/static/img/spreadsheet.svg",
                    "spreadsheet_public_component": "spreadsheet_edition.PublicSpreadsheet",
                    "is_frozen": doc.handler == "frozen_spreadsheet",
                    "share": doc,
                    "props": {
                        "resModel": "documents.document",
                        "resId": doc.id,
                        "accessToken": access_token,
                    },
                },
            )
        return super().documents_public_share(access_token, **kwargs)

    @http.route("/documents/content/<string:access_token>", type="http", auth="public")
    def documents_content(self, access_token: str, download=False, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        if doc.handler == "spreadsheet":
            raise Forbidden(_("Live spreadsheets must be exported as Excel from the editor."))
        if doc.handler == "frozen_spreadsheet":
            if not doc.excel_export:
                raise NotFound()
            raw = _to_raw_bytes(doc.excel_export)
            base_name = (doc.name or "spreadsheet").replace('"', "")
            fname = base_name if base_name.lower().endswith(".xlsx") else f"{base_name}.xlsx"
            return request.make_response(
                raw,
                headers=[
                    ("Content-Type", _XLSX_MIME),
                    ("Content-Length", str(len(raw))),
                    ("Content-Disposition", f'attachment; filename="{fname}"'),
                    ("X-Content-Type-Options", "nosniff"),
                ],
            )
        return super().documents_content(access_token, download=download, **kwargs)

    @http.route(
        ["/documents/upload/", "/documents/upload/<string:access_token>"],
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def documents_upload(self, access_token=None, folder_id=None, document_id=None, **kwargs):
        try:
            return super().documents_upload(
                access_token=access_token,
                folder_id=folder_id,
                document_id=document_id,
                **kwargs,
            )
        except UserError as exc:
            return request.make_response(
                json.dumps({"error": str(exc)}),
                status=400,
                headers=[("Content-Type", "application/json")],
            )

    def _prepare_upload_document_vals(
        self, fname: str, raw: bytes, mime: str, target_folder
    ) -> dict:
        if fname and _OSHEET_NAME_RE.search(fname):
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UserError(
                    _("Uploaded spreadsheet file '%s' is not valid JSON.", fname)
                ) from exc
            if not isinstance(parsed, dict):
                raise UserError(
                    _("Uploaded spreadsheet file '%s' must contain a JSON object.", fname)
                )
            clean_name = _OSHEET_NAME_RE.sub("", fname).strip() or _("Untitled spreadsheet")
            att = (
                request.env["ir.attachment"]
                .sudo()
                .create(
                    {"name": clean_name, "type": "binary", "raw": raw, "mimetype": _OSHEET_MIME}
                )
            )
            return {
                "name": clean_name,
                "type": "binary",
                "handler": "spreadsheet",
                "mimetype": _OSHEET_MIME,
                "attachment_id": att.id,
                "folder_id": target_folder.id if target_folder else False,
            }
        return super()._prepare_upload_document_vals(fname, raw, mime, target_folder)
