# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import http
from odoo.addons.phone_validation.tools import phone_validation
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound, UnsupportedMediaType

MAX_DEMO_RECORDING_MS = 180_000  # 3 minutes (R10)


class VoipController(http.Controller):
    @http.route("/voip/parse_phone_number", type="jsonrpc", auth="user", methods=["POST"])
    def parse_phone_number(self, data=None, **kwargs):
        payload = data or {}
        raw_number = str(payload.get("phone_number") or "").strip()
        iso = str(payload.get("iso") or "").strip().upper()
        itu = payload.get("itu")
        Country = request.env["res.country"].sudo()

        country = Country.browse()
        if raw_number.startswith("+") or raw_number.startswith("00"):
            detected_iso = request.env["voip.phone.country.mixin"]._resolve_iso_for_phone_number(
                raw_number
            )
            if detected_iso:
                country = Country._get_country_by_country_code(detected_iso)
        if not country and iso:
            country = Country._get_country_by_country_code(iso)
        if not country and itu:
            country = Country.search([("phone_code", "=", int(itu))], limit=1)
        if not country:
            country = request.env.company.country_id

        formatted = raw_number
        is_valid = False
        if raw_number and country:
            try:
                formatted = phone_validation.phone_format(
                    raw_number,
                    country.code,
                    country.phone_code,
                    force_format="INTERNATIONAL",
                    raise_exception=True,
                )
                is_valid = True
            except Exception:
                formatted = raw_number
                is_valid = False

        return {
            "countryId": country.id if country else False,
            "storeData": country._store_voip_fields()[0] if country else False,
            "phone_number": formatted,
            "isValid": is_valid,
        }

    @http.route("/voip/update_country_code", type="jsonrpc", auth="user", methods=["POST"])
    def update_country_code(self, data=None, target_country_data=None, **kwargs):
        src = data or {}
        tgt = target_country_data or {}
        raw_number = str(src.get("phone_number") or "").strip()
        src_iso = str(src.get("iso") or "").strip().upper()
        tgt_iso = str(tgt.get("iso") or "").strip().upper()
        tgt_itu = tgt.get("itu")

        Country = request.env["res.country"].sudo()
        target_country = Country._get_country_by_country_code(tgt_iso)
        if not target_country and tgt_itu:
            target_country = Country.search([("phone_code", "=", int(tgt_itu))], limit=1)

        if not raw_number or not target_country:
            return {"phone_number": raw_number, "isValid": False}

        # Strip current country prefix to recover the national number
        national = ""
        try:
            parsed = phone_validation.phone_parse(raw_number, src_iso or None)
            if parsed and getattr(parsed, "national_number", None):
                national = str(parsed.national_number)
        except Exception:
            national = ""

        if not national:
            cleaned = raw_number.strip()
            has_intl = cleaned.startswith("+") or cleaned.startswith("00")
            digits = "".join(ch for ch in cleaned if ch.isdigit())
            if cleaned.startswith("00"):
                digits = digits[2:]

            strip_itu = ""
            if has_intl:
                det_iso = request.env["voip.phone.country.mixin"]._resolve_iso_for_phone_number(
                    cleaned
                )
                if det_iso:
                    det_country = Country._get_country_by_country_code(det_iso)
                    if det_country and det_country.phone_code:
                        strip_itu = str(det_country.phone_code)
            if not strip_itu and src.get("itu"):
                strip_itu = str(src.get("itu"))
            elif not strip_itu and src_iso:
                src_country = Country._get_country_by_country_code(src_iso)
                if src_country and src_country.phone_code:
                    strip_itu = str(src_country.phone_code)

            if strip_itu and digits.startswith(strip_itu) and len(digits) > len(strip_itu):
                national = digits[len(strip_itu) :]
            else:
                national = digits.lstrip("0") or digits

        rebuilt = f"+{target_country.phone_code}{national}"
        try:
            formatted = phone_validation.phone_format(
                rebuilt,
                target_country.code,
                target_country.phone_code,
                force_format="INTERNATIONAL",
                raise_exception=True,
            )
            return {"phone_number": formatted, "isValid": True}
        except Exception:
            return {
                "phone_number": f"+{target_country.phone_code} {national}".strip(),
                "isValid": False,
            }

    @http.route(
        "/voip/upload_recording/<int:call_id>",
        type="http",
        auth="user",
        methods=["POST"],
    )
    def upload_recording(self, call_id, **kwargs):
        call = request.env["voip.call"].sudo().browse(call_id)
        if not call.exists():
            raise NotFound()
        if call.user_id != request.env.user:
            raise Forbidden()

        use_cloud = str(kwargs.get("cloud_storage") or "").lower() in ("1", "true", "yes")
        try:
            start_ms = int(kwargs.get("start_ms") or 0)
            end_ms = int(kwargs.get("end_ms") or 0)
        except (TypeError, ValueError) as err:
            raise BadRequest("Invalid recording timestamps.") from err

        if not call.is_production:
            if use_cloud:
                raise Forbidden("Cloud storage uploads are not permitted for Demo calls.")
            if end_ms <= start_ms or (end_ms - start_ms) > MAX_DEMO_RECORDING_MS:
                raise BadRequest("Demo recordings cannot exceed 3 minutes.")
        else:
            cloud_provider = (
                request.env["ir.config_parameter"].sudo().get_str("cloud_storage_provider") or ""
            )
            if not cloud_provider:
                raise Forbidden("Cloud storage must be configured for Production recordings.")
            if end_ms <= start_ms:
                end_ms = start_ms + 1000

        upload = request.httprequest.files.get("ufile") or request.httprequest.files.get("file")
        if not upload:
            raise BadRequest("Missing audio file.")
        mimetype = (upload.mimetype or upload.content_type or "").split(";")[0].strip().lower()
        if not mimetype.startswith("audio/"):
            raise UnsupportedMediaType("Recording upload must be an audio MIME type.")

        raw_bytes = upload.read()
        if not raw_bytes:
            raise BadRequest("Empty recording file.")

        artifact = (
            request.env["mail.call.artifact"]
            .sudo()
            .create(
                {
                    "voip_call_id": call.id,
                    "recording_started_by_id": request.env.uid,
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "recording_upload_pending": False,
                }
            )
        )
        attachment = (
            request.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": upload.filename or f"call_{call.id}_{start_ms}.webm",
                    "res_model": "mail.call.artifact",
                    "res_id": artifact.id,
                    "mimetype": mimetype,
                    "raw": raw_bytes,
                }
            )
        )
        artifact.write({"media_id": attachment.id})
        call.sudo().update_activity_message()
        call._notify_call_update()

        payload = {
            "attachment_id": attachment.id,
            "artifact_id": artifact.id,
        }
        if call.is_production:
            payload["upload_info"] = {"url": f"/web/content/{attachment.id}"}
        return request.make_response(
            json.dumps(payload),
            headers=[("Content-Type", "application/json")],
        )
