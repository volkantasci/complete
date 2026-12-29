# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import json
import zipfile

from odoo import _, fields, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request
from odoo.http.stream import content_disposition
from werkzeug.exceptions import Forbidden, NotFound


def _to_raw_bytes(val):
    if not val:
        return b""
    if hasattr(val, "content"):
        return bytes(val.content or b"")
    if isinstance(val, (bytes, bytearray, memoryview)):
        return bytes(val)
    if isinstance(val, str):
        return base64.b64decode(val)
    return b""


class CompleteDocumentsPortal(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "document_count" in counters:
            partner = request.env.user.partner_id
            values["document_count"] = (
                request.env["documents.document"]
                .sudo()
                .search_count([("active", "=", True), ("access_ids.partner_id", "=", partner.id)])
            )
        return values


class CompleteDocumentsController(http.Controller):
    def _resolve_document(self, access_token, require_edit=False):
        doc = request.env["documents.document"]._from_access_token(access_token)
        if not doc:
            raise NotFound()
        user = request.env.user
        is_public = user._is_public()
        if not is_public:
            perm = doc.with_user(user).user_permission
            if perm == "edit" or (perm == "view" and not require_edit):
                return doc
        link_perm = doc.access_via_link
        if link_perm == "edit" or (link_perm == "view" and not require_edit):
            return doc
        raise Forbidden()

    @http.route("/odoo/documents/<string:access_token>", type="http", auth="user", website=False)
    def documents_backend_redirect(self, access_token, **kwargs):
        return request.redirect(f"/odoo/documents?doc_token={access_token}")

    @http.route("/my/documents", type="http", auth="user", website=True)
    def portal_my_documents(self, **kwargs):
        partner = request.env.user.partner_id
        docs = (
            request.env["documents.document"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    "|",
                    ("access_ids.partner_id", "=", partner.id),
                    ("partner_id", "=", partner.id),
                ],
                order="write_date desc",
                limit=100,
            )
        )
        return request.render(
            "documents.portal_documents_page",
            {"documents": docs, "page_name": "documents"},
        )

    @http.route("/documents/<string:access_token>", type="http", auth="public", website=True)
    def documents_public_share(self, access_token, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        children = (
            doc.children_ids.filtered(lambda c: c.active)
            if doc.type == "folder"
            else request.env["documents.document"]
        )
        return request.render(
            "documents.public_share_page",
            {"document": doc, "children": children, "token": access_token},
        )

    @http.route("/documents/signup/<string:access_token>", type="http", auth="public", website=True)
    def documents_share_signup(self, access_token, **kwargs):
        return request.redirect(f"/web/login?redirect=/documents/{access_token}")

    def _get_document_inline_payload(self, doc, is_download):
        raw = _to_raw_bytes(doc.attachment_id.raw)
        mimetype = doc.attachment_id.mimetype or "application/octet-stream"
        filename = (doc.name or "document").replace('"', "")
        return raw, mimetype, filename

    @http.route("/documents/content/<string:access_token>", type="http", auth="public")
    def documents_content(self, access_token, download=False, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        if not doc.attachment_id:
            raise NotFound()
        is_download = str(download).lower() in ("1", "true", "yes")
        raw, mimetype, filename = self._get_document_inline_payload(doc, is_download)
        disp = "attachment" if is_download else "inline"
        headers = [
            ("Content-Type", mimetype),
            ("Content-Length", str(len(raw))),
            # RFC 6266: the filename is UTF-8/percent-encoded so non-Latin names do not crash
            # the WSGI header encoding (HTTP headers are latin-1).
            ("Content-Disposition", content_disposition(filename, disp)),
            ("X-Content-Type-Options", "nosniff"),
        ]
        return request.make_response(raw, headers=headers)

    @http.route("/documents/zip", type="http", auth="user")
    def documents_download_zip(self, file_ids="", zip_name="documents.zip", **kwargs):
        id_list = [int(x) for x in file_ids.split(",") if x.strip().isdigit()]
        docs = request.env["documents.document"].browse(id_list).exists()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            seen_names = set()
            for doc in docs:
                if doc.type == "binary" and doc.attachment_id:
                    arc_name = doc.name or f"document_{doc.id}"
                    if arc_name in seen_names:
                        arc_name = f"{doc.id}_{arc_name}"
                    seen_names.add(arc_name)
                    zf.writestr(arc_name, _to_raw_bytes(doc.attachment_id.raw))
        payload = buf.getvalue()
        safe_zip = (zip_name or "documents.zip").replace('"', "")
        return request.make_response(
            payload,
            headers=[
                ("Content-Type", "application/zip"),
                ("Content-Length", str(len(payload))),
                ("Content-Disposition", content_disposition(safe_zip, "attachment")),
            ],
        )

    @http.route("/documents/thumbnail/<string:access_token>", type="http", auth="public")
    def documents_thumbnail(self, access_token, width=400, height=280, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        if not doc.thumbnail:
            raise NotFound()
        raw = _to_raw_bytes(doc.thumbnail)
        return request.make_response(
            raw,
            headers=[
                ("Content-Type", "image/png"),
                ("Cache-Control", "public, max-age=3600"),
            ],
        )

    @http.route(
        "/documents/document/<int:document_id>/update_thumbnail",
        type="jsonrpc",
        auth="user",
        methods=["POST"],
    )
    def documents_update_thumbnail(self, document_id, thumbnail=None, **kwargs):
        doc = request.env["documents.document"].browse(document_id).exists()
        if not doc:
            return {"ok": False}
        doc.write(
            {
                "thumbnail": thumbnail or False,
                "thumbnail_status": "client_generated" if thumbnail else "none",
            }
        )
        return {"ok": True}

    @http.route("/documents/render_text/<string:access_token>", type="http", auth="public")
    def documents_render_text(self, access_token, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        text = ""
        if doc.attachment_id and doc.attachment_id.raw:
            text = _to_raw_bytes(doc.attachment_id.raw).decode("utf-8", errors="replace")[:50000]
        return request.make_response(
            text.encode("utf-8"),
            headers=[("Content-Type", "text/plain; charset=utf-8")],
        )

    @http.route("/documents/touch/<string:access_token>", type="jsonrpc", auth="user")
    def documents_touch_access(self, access_token, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        partner = request.env.user.partner_id
        grant = doc.access_ids.filtered(lambda a: a.partner_id == partner)
        if grant:
            grant.sudo().write({"last_access_date": fields.Datetime.now()})
        return {"touched": True}

    def _prepare_upload_document_vals(self, fname, raw, mime, target_folder):
        att = (
            request.env["ir.attachment"]
            .sudo()
            .create({"name": fname, "type": "binary", "raw": raw, "mimetype": mime})
        )
        return {
            "name": fname,
            "type": "binary",
            "attachment_id": att.id,
            "folder_id": target_folder.id if target_folder else False,
        }

    @http.route(
        ["/documents/upload/", "/documents/upload/<string:access_token>"],
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def documents_upload(self, access_token=None, folder_id=None, document_id=None, **kwargs):
        uploaded = request.httprequest.files.getlist("ufile")
        if not uploaded:
            return request.make_response(
                json.dumps({"error": _("No file provided.")}),
                status=400,
                headers=[("Content-Type", "application/json")],
            )

        target_doc = None
        target_folder = None
        if access_token:
            target = self._resolve_document(access_token, require_edit=True)
            if target.type == "folder":
                target_folder = target
            else:
                target_doc = target
        else:
            if request.env.user._is_public():
                raise Forbidden()
            if document_id and str(document_id).isdigit():
                target_doc = request.env["documents.document"].browse(int(document_id)).exists()
            elif folder_id and str(folder_id).isdigit():
                target_folder = request.env["documents.document"].browse(int(folder_id)).exists()

        created_ids = []
        env_doc = (
            request.env["documents.document"].sudo()
            if access_token
            else request.env["documents.document"]
        )
        for ufile in uploaded:
            raw = ufile.read()
            fname = ufile.filename or _("Uploaded File")
            mime = ufile.mimetype or "application/octet-stream"
            if target_doc:
                target_doc.replace_attachment(fname, raw, mimetype=mime)
                created_ids.append(target_doc.id)
            else:
                doc_vals = self._prepare_upload_document_vals(fname, raw, mime, target_folder)
                doc = env_doc.create(doc_vals)
                created_ids.append(doc.id)

        return request.make_response(
            json.dumps({"ids": created_ids}),
            headers=[("Content-Type", "application/json")],
        )

    @http.route("/documents/pdf_split", type="jsonrpc", auth="user", methods=["POST"])
    def documents_pdf_split(self, ids=None, new_files=None, **kwargs):
        docs = request.env["documents.document"].browse(ids or []).exists()
        created = request.env["documents.document"]
        for doc in docs:
            created |= doc._pdf_split(new_files=new_files)
        return {"created_ids": created.ids}

    @http.route("/documents/pdf_first_page/<string:access_token>", type="http", auth="public")
    def documents_pdf_first_page(self, access_token, **kwargs):
        doc = self._resolve_document(access_token, require_edit=False)
        if not doc.attachment_id:
            raise NotFound()
        raw = _to_raw_bytes(doc.attachment_id.raw)
        try:
            from pypdf import PdfReader, PdfWriter

            reader = PdfReader(io.BytesIO(raw))
            if reader.pages:
                writer = PdfWriter()
                writer.add_page(reader.pages[0])
                out = io.BytesIO()
                writer.write(out)
                raw = out.getvalue()
        except Exception:
            pass
        return request.make_response(
            raw,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Length", str(len(raw))),
            ],
        )
