# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .sign_pdf_utils import as_raw_bytes


class SignLog(models.Model):
    _name = "sign.log"
    _description = "Signature Audit Log"
    _order = "log_date asc, id asc"

    log_date = fields.Datetime(
        string="Date",
        required=True,
        default=fields.Datetime.now,
    )
    sign_request_id = fields.Many2one(
        "sign.request",
        string="Signature Request",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sign_request_item_id = fields.Many2one(
        "sign.request.item",
        string="Signer Item",
        ondelete="set null",
    )
    user_id = fields.Many2one(
        "res.users",
        string="User",
        groups="sign.group_sign_manager",
        ondelete="set null",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Contact",
        index="btree_not_null",
        ondelete="set null",
    )
    latitude = fields.Float(
        string="Latitude",
        digits=(10, 7),
        groups="sign.group_sign_manager",
    )
    longitude = fields.Float(
        string="Longitude",
        digits=(10, 7),
        groups="sign.group_sign_manager",
    )
    ip = fields.Char(
        string="IP Address",
        required=True,
        default="0.0.0.0",
        groups="sign.group_sign_manager",
    )
    log_hash = fields.Char(string="Hash", readonly=True)
    token = fields.Char(string="Token", groups="base.group_system")
    action = fields.Selection(
        [
            ("create", "Creation"),
            ("open", "Open"),
            ("save", "Save"),
            ("sign", "Signature"),
            ("refuse", "Refusal"),
            ("cancel", "Cancellation"),
            ("update_mail", "Mail Update"),
            ("update", "Update"),
        ],
        string="Action",
        required=True,
    )
    request_state = fields.Selection(
        [
            ("shared", "Shared"),
            ("scheduled", "Scheduled"),
            ("sent", "To Sign"),
            ("signed", "Signed"),
            ("refused", "Refused"),
            ("canceled", "Cancelled"),
            ("expired", "Expired"),
        ],
        string="Request State",
        groups="sign.group_sign_manager",
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = self.browse()
        for vals in vals_list:
            req = self.env["sign.request"].sudo().browse(vals.get("sign_request_id"))
            if req.exists() and not vals.get("request_state"):
                vals["request_state"] = req.state
            if not vals.get("log_date"):
                vals["log_date"] = fields.Datetime.now()
            if not vals.get("ip"):
                vals["ip"] = "0.0.0.0"
            rec = super().create([vals])
            computed_hash = rec._get_or_check_hash(check=False)
            if computed_hash:
                # Write log_hash directly via SQL during creation while preserving immutability
                self.env.cr.execute(
                    "UPDATE sign_log SET log_hash = %s WHERE id = %s",
                    (computed_hash, rec.id),
                )
                rec.invalidate_recordset(["log_hash"])
            records |= rec
        return records

    def write(self, vals):
        raise ValidationError(_("Signature audit log records are immutable and cannot be edited."))

    def unlink(self):
        if self.env.context.get("sign_allow_cascade_unlink"):
            return super().unlink()
        raise ValidationError(
            _("Signature audit log records are append-only and cannot be deleted.")
        )

    def _canonical_sign_payload(self):
        self.ensure_one()
        rec_sudo = self.sudo()
        req = rec_sudo.sign_request_id
        values_payload = []
        if rec_sudo.token:
            item_rec = req.request_item_ids.filtered(lambda ri: ri.access_token == rec_sudo.token)
            for iv in item_rec.sign_item_value_ids.sorted(key=lambda v: (v.sign_item_id.id, v.id)):
                values_payload.append(
                    {
                        "item_id": iv.sign_item_id.id,
                        "value": iv.value or "",
                        "frame_value": iv.frame_value or "",
                    }
                )
        meta = {
            "action": rec_sudo.action or "",
            "ip": rec_sudo.ip or "",
            "latitude": round(float(rec_sudo.latitude or 0.0), 7),
            "log_date": fields.Datetime.to_string(rec_sudo.log_date) if rec_sudo.log_date else "",
            "longitude": round(float(rec_sudo.longitude or 0.0), 7),
            "partner_id": rec_sudo.partner_id.id or 0,
            "request_state": rec_sudo.request_state or "",
            "values": values_payload,
        }
        return json.dumps(meta, sort_keys=True, separators=(",", ":"))

    def _get_or_check_hash(self, check=False):
        """Compute or verify the SHA-256 hash chain entry for create/sign logs (R8)."""
        self.ensure_one()
        rec_sudo = self.sudo()
        if rec_sudo.action == "create":
            first_doc = rec_sudo.sign_request_id.template_id.document_ids.sorted(
                key=lambda d: (d.sequence, d.id)
            )[:1]
            raw_bytes = as_raw_bytes(first_doc.attachment_id.raw) if first_doc else b""
            b64_bytes = base64.b64encode(raw_bytes or b"")
            digest = hashlib.sha256(b64_bytes).hexdigest()
            return (digest == rec_sudo.log_hash) if check else digest
        if rec_sudo.action == "sign":
            prior = self.sudo().search(
                [
                    ("sign_request_id", "=", rec_sudo.sign_request_id.id),
                    ("action", "in", ("create", "sign")),
                    ("id", "<", rec_sudo.id),
                ],
                order="id desc",
                limit=1,
            )
            prev_hash = (prior.log_hash or "") if prior else ""
            payload = prev_hash + rec_sudo._canonical_sign_payload()
            digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            return (digest == rec_sudo.log_hash) if check else digest
        return True if check else False

    def _check_document_integrity(self):
        """Return True iff every create/sign entry in the chain matches its recomputed SHA-256."""
        chained = self.sudo().filtered(lambda entry: entry.action in ("create", "sign"))
        if not chained:
            return True
        for entry in chained.sorted(key=lambda e: e.id):
            if not entry.log_hash or not entry._get_or_check_hash(check=True):
                return False
        return True
