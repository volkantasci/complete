# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import zipfile
from urllib.parse import urlencode

from markupsafe import Markup
from odoo import _, fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import format_date
from odoo.tools.constants import IN_MAX
from odoo.tools.json import json_default
from odoo.tools.json import scriptsafe as json_scriptsafe
from odoo.tools.misc import split_every

from ..models.sign_pdf_utils import as_decoded_binary, as_raw_bytes


class SignController(http.Controller):
    def _find_request_and_item(self, sign_request_id, token):
        req = request.env["sign.request"].sudo().browse(int(sign_request_id)).exists()
        if not req:
            return False, False
        item = req.request_item_ids.filtered(lambda ri: ri.access_token == token)[:1]
        if item:
            return req, item
        if req.access_token == token:
            return req, False
        return False, False

    def _build_document_context(self, req, current_item=False, token="", portal_back=False):
        docs = req.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        roles = req.template_id.sign_item_role_ids.sorted(key=lambda r: (r.sequence, r.id))
        role_color = {r.id: idx % 12 for idx, r in enumerate(roles)}

        # Gather already saved values across all signers in batches so large
        # requests do not keep every long signature data URI in memory (R17).
        saved_values = {}
        value_pool = []
        pool_index = {}

        def _pool_value(raw):
            text = raw or ""
            if len(text) > 1024:
                ref = pool_index.get(text)
                if ref is None:
                    ref = str(len(value_pool))
                    pool_index[text] = ref
                    value_pool.append(text)
                return None, ref
            return text, None

        value_model = req.env["sign.request.item.value"].sudo()
        for batch in split_every(IN_MAX, req.request_item_ids.ids):
            for values in value_model.search([("sign_request_item_id", "in", batch)]):
                ri = values.sign_request_item_id
                value_text, value_ref = _pool_value(values.value)
                frame_text, frame_ref = _pool_value(values.frame_value)
                saved_values[values.sign_item_id.id] = {
                    "value": value_text,
                    "value_ref": value_ref,
                    "frame_value": frame_text,
                    "frame_value_ref": frame_ref,
                    "frame_has_hash": values.frame_has_hash,
                    "frame_hash": ri.frame_hash or "",
                    "signer_state": ri.state,
                }
                values.invalidate_recordset(["value", "frame_value"])

        # Pre-fill auto values for active signer
        auto_values = {}
        if current_item and current_item.state == "sent" and req.state in ("sent", "shared"):
            for item in req.template_id.sign_item_ids.filtered(
                lambda i: i.responsible_id == current_item.role_id
            ):
                if item.id not in saved_values:
                    auto_values[item.id] = current_item._get_auto_field_value(item)

        doc_list = []
        for doc in docs:
            items_payload = []
            for item in doc.sign_item_ids.filtered(lambda i: i.page > 0):
                sv = saved_values.get(item.id)
                is_mine = bool(
                    current_item
                    and current_item.state == "sent"
                    and req.state in ("sent", "shared")
                    and item.responsible_id == current_item.role_id
                )
                val_str = sv["value"] if sv else auto_values.get(item.id, "")
                item_payload = {
                        "id": item.id,
                        "document_id": doc.id,
                        "type_id": item.type_id.id,
                        "item_type": item.type_id.item_type,
                        "type_name": item.type_id.name,
                        "tip": item.type_id.tip or "Fill in",
                        "placeholder": item.name or item.type_id.placeholder or item.type_id.name,
                        "responsible_id": item.responsible_id.id,
                        "role_name": item.responsible_id.name if item.responsible_id else "",
                        "color_idx": role_color.get(item.responsible_id.id, 0),
                        "required": item.required,
                        "constant": item.constant,
                        "editable": bool(is_mine and not item.constant),
                        "page": item.page,
                        "posX": item.posX,
                        "posY": item.posY,
                        "width": item.width,
                        "height": item.height,
                        "alignment": item.alignment or "left",
                        "option_ids": [o.value for o in item.option_ids],
                        "radio_set_id": item.radio_set_id.id if item.radio_set_id else False,
                        "value": val_str,
                        "frame_value": sv["frame_value"] if sv else "",
                        "frame_has_hash": sv["frame_has_hash"] if sv else False,
                        "frame_hash": (sv["frame_hash"] if sv else "")
                        or (current_item.frame_hash if current_item else ""),
                    }
                if sv and sv.get("value_ref") is not None:
                    item_payload.pop("value", None)
                    item_payload["value_ref"] = sv["value_ref"]
                if sv and sv.get("frame_value_ref") is not None:
                    item_payload.pop("frame_value", None)
                    item_payload["frame_value_ref"] = sv["frame_value_ref"]
                items_payload.append(item_payload)
            pdf_kind = "completed" if req.state == "signed" else "origin"
            doc_list.append(
                {
                    "id": doc.id,
                    "name": doc.name or f"{req.reference}.pdf",
                    "num_pages": doc.num_pages,
                    "pdf_url": f"/sign/download/{req.id}/{token}/{pdf_kind}/{doc.id}?inline=1",
                    "items": items_payload,
                }
            )

        signers_payload = []
        for ri in req.request_item_ids:
            signers_payload.append(
                {
                    "id": ri.id,
                    "partner_id": ri.partner_id.id if ri.partner_id else False,
                    "name": ri.partner_id.name if ri.partner_id else _("Public User"),
                    "email": ri.signer_email or "",
                    "role_name": ri.role_id.name if ri.role_id else "",
                    "state": ri.state,
                    "signing_date": format_date(request.env, ri.signing_date)
                    if ri.signing_date
                    else "",
                    "is_current": bool(current_item and ri.id == current_item.id),
                    "mail_sent_order": ri.mail_sent_order,
                    "is_mail_sent": ri.is_mail_sent,
                    "change_authorized": ri.change_authorized,
                    "auth_method": ri.auth_method or False,
                }
            )

        user = request.env.user
        stored_sig = ""
        stored_init = ""
        if not user._is_public():
            if user.sudo().sign_signature_data:
                stored_sig = "data:image/png;base64," + user.sudo().sign_signature_data.decode()
            if user.sudo().sign_initials_data:
                stored_init = "data:image/png;base64," + user.sudo().sign_initials_data.decode()

        company = req.communication_company_id or request.env.company
        return {
            "request_id": req.id,
            "reference": req.reference,
            "state": req.state,
            "token": token,
            "request_token": req.access_token,
            "company_id": company.id,
            "company_name": company.name,
            "is_shared": req.state == "shared",
            "is_signable": bool(
                current_item and current_item.state == "sent" and req.state in ("sent", "shared")
            ),
            "need_my_signature": bool(
                not user._is_public()
                and req.state == "sent"
                and req.request_item_ids.filtered(
                    lambda ri: ri.state == "sent" and ri.partner_id == user.partner_id
                )
            ),
            "current_signer": {
                "id": current_item.id,
                "name": current_item.partner_id.name if current_item.partner_id else "",
                "email": current_item.signer_email or "",
                "phone": (current_item.partner_id.phone if current_item.partner_id else "") or "",
                "role_name": current_item.role_id.name if current_item.role_id else "",
                "state": current_item.state,
                "frame_hash": current_item.frame_hash or "",
                "change_authorized": current_item.change_authorized,
                "auth_method": current_item.auth_method or False,
            }
            if current_item
            else False,
            "stored_signature": stored_sig,
            "stored_initials": stored_init,
            "signers": signers_payload,
            "documents": doc_list,
            "tag_ids": [{"id": t.id, "name": t.name, "color": t.color} for t in req.template_tags],
            "all_tags": [
                {"id": t.id, "name": t.name, "color": t.color}
                for t in request.env["sign.template.tag"].sudo().search([])
            ],
            "close_values": req.get_close_values(),
            "value_pool": value_pool,
            "portal_back": portal_back,
            "portal_item_id": current_item.id if current_item else False,
            "refuse_on_load": request.params.get("refuse_document") == "1",
        }

    # --- Public & Portal HTTP Routes ---

    @http.route("/sign/<string:share_link>", type="http", auth="public", website=False)
    def legacy_share_redirect(self, share_link, **kw):
        item = (
            request.env["sign.request.item"]
            .sudo()
            .search(
                [
                    ("access_token", "=", share_link),
                    ("sign_request_id.state", "=", "shared"),
                ],
                limit=1,
            )
        )
        if not item:
            return request.render("sign.sign_page_not_found", status=404)
        return request.redirect(
            f"/sign/document/mail/{item.sign_request_id.id}/{item.access_token}"
        )

    @http.route(
        "/sign/document/mail/<int:sign_request_id>/<string:token>",
        type="http",
        auth="public",
    )
    def sign_document_from_mail(
        self, sign_request_id, token, timestamp=None, exp=None, refuse_document=None, **kw
    ):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req:
            return request.render("sign.sign_page_not_found", status=404)
        today = fields.Date.context_today(req)
        if req.state == "expired" or (
            req.validity and req.validity < today and req.state == "sent"
        ):
            return request.render("sign.sign_page_not_found", {"expired_doc": True}, status=404)
        if item and timestamp and exp and not item._validate_expiry(timestamp, exp):
            return request.render(
                "sign.sign_page_expired_link",
                {
                    "sign_request": req,
                    "sign_request_item": item,
                    "token": token,
                },
            )
        if item:
            item.sudo().write({"access_via_link": True})
        qs = f"?{urlencode({'refuse_document': '1'})}" if refuse_document == "1" else ""
        return request.redirect(f"/sign/document/{sign_request_id}/{token}{qs}")

    @http.route(
        "/sign/document/<int:sign_request_id>/<string:token>",
        type="http",
        auth="public",
        website=True,
    )
    def sign_document_public(self, sign_request_id, token, portal=None, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req:
            return request.render("sign.sign_page_not_found", status=404)
        today = fields.Date.context_today(req)
        if req.state == "expired" or (
            req.validity and req.validity < today and req.state == "sent"
        ):
            return request.render("sign.sign_page_not_found", {"expired_doc": True}, status=404)

        # Internal Sign backend users visiting a completed/request link open backend preview
        user = request.env.user
        if (
            not user._is_public()
            and user.has_group("sign.group_sign_user")
            and not portal
            and (not item or req.state == "signed")
        ):
            document_count = len(req.template_id.document_ids)
            return request.redirect(
                f"/odoo/sign.request/{req.id}/action-sign.Document"
                f"?token={token}&document_count={document_count}"
            )

        request.env["sign.log"].sudo().create(
            {
                "sign_request_id": req.id,
                "sign_request_item_id": item.id if item else False,
                "partner_id": item.partner_id.id if item and item.partner_id else False,
                "user_id": user.id if not user._is_public() else False,
                "action": "open",
                "request_state": req.state,
                "ip": request.httprequest.remote_addr or "0.0.0.0",
            }
        )
        ctx = self._build_document_context(
            req, current_item=item, token=token, portal_back=bool(portal)
        )
        value_pool = ctx.pop("value_pool", [])
        session_info = request.env["ir.http"].get_frontend_session_info()
        return request.render(
            "sign.doc_sign",
            {
                "sign_request": req,
                "company": req.communication_company_id or request.env.company,
                "value_pool": value_pool,
                "sign_payload_json": Markup(json_scriptsafe.dumps(ctx, default=json_default)),
                "session_info_json": Markup(
                    json_scriptsafe.dumps(session_info, default=json_default)
                ),
            },
        )

    @http.route(
        "/sign/resend_expired_link/<int:sign_request_id>/<string:token>",
        type="http",
        auth="public",
        methods=["POST", "GET"],
        csrf=False,
    )
    def resend_expired_link(self, sign_request_id, token, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item or item.state != "sent" or req.state != "sent":
            return request.render("sign.sign_page_not_found", status=404)
        item.send_signature_accesses()
        return request.render(
            "sign.sign_page_expired_link",
            {
                "sign_request": req,
                "sign_request_item": item,
                "token": token,
                "resent": True,
            },
        )

    @http.route("/sign/terms", type="http", auth="public")
    def sign_terms_page(self, **kw):
        use_terms = (
            request.env["ir.config_parameter"].sudo().get_str("sign.use_sign_terms", "") == "True"
        )
        company = request.env.company.sudo()
        if not use_terms or company.sign_terms_type != "html":
            return request.render("sign.sign_page_not_found", status=404)
        return request.render(
            "sign.sign_terms_template",
            {
                "company": company,
                "terms_html": company.sign_terms_html or "",
            },
        )

    @http.route(
        [
            "/sign/download/<int:sign_request_id>/<string:token>/<string:kind>",
            "/sign/download/<int:sign_request_id>/<string:token>/<string:kind>/<int:doc_id>",
        ],
        type="http",
        auth="public",
    )
    def sign_download(self, sign_request_id, token, kind, doc_id=None, inline=None, **kw):
        req, _item = self._find_request_and_item(sign_request_id, token)
        if not req:
            return request.not_found()

        if kind == "log":
            cert_bytes = req._render_certificate_pdf()
            if not cert_bytes:
                return request.not_found()
            return request.make_response(
                cert_bytes,
                headers=[
                    ("Content-Type", "application/pdf"),
                    (
                        "Content-Disposition",
                        content_disposition(f"Certificate_{req.reference}.pdf"),
                    ),
                ],
            )

        if kind == "partial" and not request.env.user.has_group("sign.group_sign_user"):
            raise AccessError(_("Partial downloads are restricted to internal Sign users."))

        docs = req.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        if doc_id:
            docs = docs.filtered(lambda d: d.id == int(doc_id))
        if not docs:
            return request.not_found()

        def _bytes_for_doc(doc):
            if kind == "completed" and req.state == "signed":
                rds = req._ensure_request_documents()
                rd = rds.filtered(lambda r: r.document_id == doc)[:1]
                if rd and rd.state != "completed":
                    rd._finalize_documents()
                if rd and rd.file:
                    return as_decoded_binary(rd.file)
            if kind == "partial":
                rds = req._ensure_request_documents()
                rd = rds.filtered(lambda r: r.document_id == doc)[:1]
                if rd:
                    rd._apply_completed_items()
                    if rd.file:
                        return as_decoded_binary(rd.file)
            return as_raw_bytes(doc.attachment_id.raw)

        if len(docs) == 1:
            pdf_bytes = _bytes_for_doc(docs[0])
            fname = docs[0].name or f"{req.reference}.pdf"
            disp = f'inline; filename="{fname}"' if inline else content_disposition(fname)
            return request.make_response(
                pdf_bytes,
                headers=[("Content-Type", "application/pdf"), ("Content-Disposition", disp)],
            )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for idx, doc in enumerate(docs, start=1):
                fname = doc.name or f"document_{idx}.pdf"
                zf.writestr(fname, _bytes_for_doc(doc))
            if kind == "completed" and req.state == "signed":
                cert = req._render_certificate_pdf()
                if cert:
                    zf.writestr(f"Certificate_{req.reference}.pdf", cert)
        return request.make_response(
            buf.getvalue(),
            headers=[
                ("Content-Type", "application/zip"),
                ("Content-Disposition", content_disposition(f"{req.reference}.zip")),
            ],
        )

    @http.route("/sign/download/zip/<string:ids>", type="http", auth="user")
    def sign_download_zip_multi(self, ids, **kw):
        if not request.env.user.has_group("sign.group_sign_user"):
            raise AccessError(_("Batch download requires Sign user access."))
        id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()]
        reqs = request.env["sign.request"].browse(id_list).exists()
        reqs.check_access("read")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for req in reqs:
                docs = req.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
                rds = req.sudo()._ensure_request_documents() if req.state == "signed" else False
                for idx, doc in enumerate(docs, start=1):
                    raw = as_raw_bytes(doc.sudo().attachment_id.raw)
                    if rds:
                        rd = rds.filtered(lambda r, d=doc: r.document_id == d)[:1]
                        if rd and rd.state != "completed":
                            rd._finalize_documents()
                        if rd and rd.file:
                            raw = as_decoded_binary(rd.file)
                    zf.writestr(f"{req.id}_{req.reference}_{idx}.pdf", raw)
        return request.make_response(
            buf.getvalue(),
            headers=[
                ("Content-Type", "application/zip"),
                ("Content-Disposition", content_disposition("signature_requests.zip")),
            ],
        )

    # --- JSON-RPC Routes ---

    @http.route(
        "/sign/get_document/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="user",
    )
    def get_document_json(self, sign_request_id, token, **kw):
        req = request.env["sign.request"].browse(int(sign_request_id)).exists()
        if not req:
            raise UserError(_("Signature request not found."))
        req.check_access("read")
        req_sudo, item = self._find_request_and_item(sign_request_id, token)
        if not req_sudo:
            req_sudo = req.sudo()
            item = req_sudo.request_item_ids.filtered(
                lambda ri: ri.partner_id == request.env.user.partner_id
            )[:1]
            token = item.access_token if item else req_sudo.access_token
        return self._build_document_context(req_sudo, current_item=item, token=token)

    @http.route(
        "/sign/get_original_documents/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="user",
    )
    def get_original_documents(self, sign_request_id, token, **kw):
        req, _item = self._find_request_and_item(sign_request_id, token)
        if not req:
            return {"documents": [], "is_partially_signed": False}
        docs = req.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        return {
            "documents": [
                {
                    "id": d.id,
                    "name": d.name or f"{req.reference}.pdf",
                    "url": f"/sign/download/{req.id}/{token}/origin/{d.id}",
                }
                for d in docs
            ],
            "is_partially_signed": req.start_sign and req.state != "signed",
        }

    @http.route(
        "/sign/get_completed_documents/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="user",
    )
    def get_completed_documents(self, sign_request_id, token, **kw):
        req, _item = self._find_request_and_item(sign_request_id, token)
        if not req:
            return {"documents": []}
        if req.state == "signed" and not req.completed_document_attachment_ids:
            req._generate_completed_documents()
        docs = req.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        return {
            "documents": [
                {
                    "id": d.id,
                    "name": d.name or f"{req.reference}.pdf",
                    "url": f"/sign/download/{req.id}/{token}/completed/{d.id}",
                }
                for d in docs
            ],
            "zip_url": f"/sign/download/{req.id}/{token}/completed",
            "certificate_url": f"/sign/download/{req.id}/{token}/log",
        }

    @http.route("/sign/update_user_signature", type="jsonrpc", auth="user")
    def update_user_signature(self, sign_type="signature", signature=None, frame=None, **kw):
        user = request.env.user.sudo()

        def _strip(b64_str):
            if not b64_str:
                return False
            return b64_str.split(",", 1)[1] if "," in b64_str else b64_str

        if sign_type == "initial":
            vals = {"sign_initials_data": _strip(signature)}
            if frame is not None:
                vals["sign_initials_frame"] = _strip(frame)
            user.write(vals)
        else:
            vals = {"sign_signature_data": _strip(signature)}
            if frame is not None:
                vals["sign_signature_frame"] = _strip(frame)
            user.write(vals)
        return True

    @http.route(
        "/sign/send_public/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="public",
    )
    def send_public(self, sign_request_id, token, name="", mail="", **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or req.state != "shared" or not item:
            raise UserError(_("Shared signature link is invalid or inactive."))
        if not mail or "@" not in mail:
            raise ValidationError(_("Provide a valid email address to sign this document."))
        partner = request.env["res.partner"].sudo().search([("email", "=", mail)], limit=1)
        if not partner:
            partner = (
                request.env["res.partner"].sudo().create({"name": name or mail, "email": mail})
            )
        child_req = req.with_context(no_sign_mail=True).copy(
            {
                "state": "sent",
                "send_channel": "shared",
                "validity": req.validity,
                "request_item_ids": [
                    (
                        0,
                        0,
                        {
                            "role_id": item.role_id.id,
                            "partner_id": partner.id,
                            "access_via_link": True,
                        },
                    )
                ],
            }
        )
        child_item = child_req.request_item_ids[:1]
        return {
            "requestID": child_req.id,
            "requestToken": child_item.access_token,
            "accessToken": child_req.access_token,
        }

    @http.route(
        "/sign/send-sms/<int:sign_request_id>/<string:token>/<string:phone_number>",
        type="jsonrpc",
        auth="public",
    )
    def send_sms_code(self, sign_request_id, token, phone_number, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item or item.state != "sent":
            return False
        return item._send_sms(phone_number)

    @http.route(
        [
            "/sign/sign/<int:sign_request_id>/<string:token>",
            "/sign/sign/<int:sign_request_id>/<string:token>/<string:sms_token>",
        ],
        type="jsonrpc",
        auth="public",
    )
    def sign_submit(self, sign_request_id, token, sms_token=None, signature=None, frame=None, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item:
            return {"success": False, "error": _("Signature link is invalid.")}
        if item.auth_method == "sms" and item.sms_token:
            if not sms_token or str(sms_token).strip() != str(item.sms_token).strip():
                return {
                    "success": False,
                    "sms_error": True,
                    "error": _("Invalid verification code."),
                }
        try:
            item.sign(signature or {}, frame_values=frame or {})
        except (ValidationError, UserError) as exc:
            return {"success": False, "error": str(exc)}
        return {
            "success": True,
            "state": req.state,
            "request_token": req.access_token,
            "completed": req.state == "signed",
            "download_url": f"/sign/download/{req.id}/{token}/completed"
            if req.state == "signed"
            else "",
            "certificate_url": f"/sign/download/{req.id}/{token}/log"
            if req.state == "signed"
            else "",
            "close_values": req.get_close_values(),
        }

    @http.route(
        "/sign/refuse/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="public",
    )
    def refuse_submit(self, sign_request_id, token, refusal_reason="", name=None, email=None, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item:
            return {"success": False, "error": _("Invalid signature request.")}
        item._refuse(refusal_reason=refusal_reason, name=name, email=email)
        return {"success": True}

    @http.route(
        "/sign/save_location/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="public",
    )
    def save_location(self, sign_request_id, token, latitude=0.0, longitude=0.0, **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item:
            return False
        item.sudo().write(
            {"latitude": float(latitude or 0.0), "longitude": float(longitude or 0.0)}
        )
        return True

    @http.route("/sign/render_assets_pdf_iframe", type="jsonrpc", auth="public")
    def render_assets_pdf_iframe(self, **kw):
        return request.env["ir.qweb"]._render("sign.assets_pdf_iframe_snippet")

    @http.route(
        "/sign/sign_request_state/<int:sign_request_id>/<string:token>",
        type="jsonrpc",
        auth="public",
    )
    def sign_request_state(self, sign_request_id, token, **kw):
        req, _item = self._find_request_and_item(sign_request_id, token)
        return req.state if req else False

    @http.route("/sign/sign_request_items", type="jsonrpc", auth="public")
    def other_sign_request_items(self, request_id=None, token=None, **kw):
        partner = False
        if request_id and token:
            _req, cur = self._find_request_and_item(request_id, token)
            if cur and cur.partner_id:
                partner = cur.partner_id
        if not partner and not request.env.user._is_public():
            partner = request.env.user.partner_id
        if not partner:
            return []
        dom = [
            ("partner_id", "=", partner.id),
            ("state", "=", "sent"),
            ("sign_request_id.state", "=", "sent"),
        ]
        if request_id:
            dom.append(("sign_request_id", "!=", int(request_id)))
        others = request.env["sign.request.item"].sudo().search(dom, order="id desc", limit=3)
        return [
            {
                "id": ri.id,
                "request_id": ri.sign_request_id.id,
                "name": ri.sign_request_id.reference,
                "sender": ri.sign_request_id.create_uid.name,
                "date": format_date(request.env, ri.sign_request_id.create_date),
                "sign_url": f"/sign/document/{ri.sign_request_id.id}/{ri.access_token}",
            }
            for ri in others
        ]

    @http.route("/sign/delegate_signing/", type="jsonrpc", auth="public")
    def delegate_signing(self, sign_request_id=None, token=None, name="", email="", **kw):
        req, item = self._find_request_and_item(sign_request_id, token)
        if not req or not item:
            return {"success": False, "error": _("Invalid signature link.")}
        try:
            item.delegate_signer(name=name, email=email)
        except (UserError, ValidationError) as exc:
            return {"success": False, "error": str(exc)}
        return {"success": True}
