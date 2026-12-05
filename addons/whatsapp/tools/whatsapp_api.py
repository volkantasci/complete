# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import uuid

import requests
from odoo import _

META_GRAPH_BASE_URL = "https://graph.facebook.com/v23.0"


class WhatsAppError(Exception):
    def __init__(self, message="", error_code=False, failure_type="unknown"):
        super().__init__(message)
        self.error_message = message
        self.error_code = error_code
        self.failure_type = failure_type


class WhatsAppApi:
    """Clean-room client supporting direct Meta Cloud API v23.0 and offline Sandbox mode."""

    def __init__(self, wa_account_id):
        wa_account_id.ensure_one()
        self.wa_account = wa_account_id
        self.is_sandbox = bool(wa_account_id.is_sandbox)
        self.phone_uid = wa_account_id.phone_uid
        self.account_uid = wa_account_id.account_uid
        self.token = wa_account_id.sudo().token

    def _log_debug(self, method, endpoint, payload=None, response_data=None):
        if self.wa_account.debug_logging:
            self.wa_account._add_ir_log(
                f"{method} {endpoint}",
                json.dumps({"payload": payload, "response": response_data}, default=str)[:4000],
            )

    def _request(self, method, endpoint, data=None, files=None, params=None):
        url = f"{META_GRAPH_BASE_URL}/{endpoint.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self.token}"}
        try:
            resp = requests.request(
                method,
                url,
                headers=headers,
                json=data if files is None else None,
                data=data if files is not None else None,
                files=files,
                params=params,
                timeout=15,
            )
            body = resp.json() if resp.content else {}
        except requests.RequestException as exc:
            self._log_debug(method, endpoint, data, str(exc))
            raise WhatsAppError(str(exc), failure_type="network") from exc

        self._log_debug(method, endpoint, data, body)
        if resp.status_code >= 400 or "error" in body:
            err = body.get("error") or {}
            code = err.get("code")
            msg = err.get("message") or _("WhatsApp API request failed.")
            ftype = (
                "whatsapp_unrecoverable" if code in (100, 190, 131026) else "whatsapp_recoverable"
            )
            raise WhatsAppError(msg, error_code=code, failure_type=ftype)
        return body

    def test_connection(self):
        if self.is_sandbox:
            phone = self.wa_account.phone_number or "+1 555 234 5678"
            result = {"display_phone_number": phone, "verified_name": self.wa_account.name}
            self._log_debug("SANDBOX", f"{self.phone_uid}", None, result)
            return result
        return self._request("GET", f"{self.phone_uid}")

    def sync_templates(self):
        if self.is_sandbox:
            result = {"data": []}
            self._log_debug("SANDBOX", f"{self.account_uid}/message_templates", None, result)
            return result
        return self._request("GET", f"{self.account_uid}/message_templates", params={"limit": 100})

    def submit_template(self, template_payload):
        if self.is_sandbox:
            uid = f"wa_tpl_sandbox_{uuid.uuid4().hex[:12]}"
            result = {"id": uid, "status": "APPROVED"}
            self._log_debug(
                "SANDBOX", f"{self.account_uid}/message_templates", template_payload, result
            )
            return result
        return self._request("POST", f"{self.account_uid}/message_templates", data=template_payload)

    def get_template_data(self, template_uid):
        if self.is_sandbox:
            result = {"id": template_uid, "status": "APPROVED", "quality_score": {"score": "GREEN"}}
            self._log_debug("SANDBOX", f"{template_uid}", None, result)
            return result
        return self._request("GET", f"{template_uid}")

    def send_whatsapp(self, number, message_type, send_vals, parent_message_id=False):
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": number,
            "type": message_type,
            message_type: send_vals,
        }
        if parent_message_id:
            payload["context"] = {"message_id": parent_message_id}
        if self.is_sandbox:
            uid = f"wamid.sandbox.{uuid.uuid4().hex}"
            result = {"messages": [{"id": uid}]}
            self._log_debug("SANDBOX", f"{self.phone_uid}/messages", payload, result)
            return uid
        body = self._request("POST", f"{self.phone_uid}/messages", data=payload)
        msgs = body.get("messages") or []
        return msgs[0].get("id") if msgs else False

    def upload_media(self, raw_bytes, mimetype, filename):
        if self.is_sandbox:
            media_uid = f"wa_media_sandbox_{uuid.uuid4().hex[:10]}"
            self._log_debug(
                "SANDBOX", f"{self.phone_uid}/media", {"filename": filename}, {"id": media_uid}
            )
            return media_uid
        body = self._request(
            "POST",
            f"{self.phone_uid}/media",
            data={"messaging_product": "whatsapp"},
            files={"file": (filename, raw_bytes, mimetype)},
        )
        return body.get("id")

    def update_blocklist(self, phone_numbers, block=True):
        if self.is_sandbox:
            result = {"block_users": {"added_users" if block else "removed_users": phone_numbers}}
            self._log_debug("SANDBOX", f"{self.phone_uid}/block_users", phone_numbers, result)
            return result
        method = "POST" if block else "DELETE"
        return self._request(
            method,
            f"{self.phone_uid}/block_users",
            data={
                "messaging_product": "whatsapp",
                "block_users": [{"user": num} for num in phone_numbers],
            },
        )
