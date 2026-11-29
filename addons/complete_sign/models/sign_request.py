# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import secrets
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .sign_template import compute_binary_sha256


class CompleteSignRequest(models.Model):
    _name = "complete.sign.request"
    _description = "Electronic Signature Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    reference = fields.Char(
        string="Reference",
        default="New",
        readonly=True,
        copy=False,
    )
    subject = fields.Char(required=True, tracking=True)
    template_id = fields.Many2one(
        comodel_name="complete.sign.template",
        string="Template",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    owner_id = fields.Many2one(
        comodel_name="res.users",
        string="Coordinator",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    routing_mode = fields.Selection(
        selection=[
            ("parallel", "Parallel (All Signers Together)"),
            ("sequential", "Sequential (Ordered by Step)"),
        ],
        default="sequential",
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("sent", "In Progress"),
            ("signed", "Completed"),
            ("refused", "Declined"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    document_data = fields.Binary(string="Document to Sign", attachment=True)
    document_filename = fields.Char(string="Filename")
    source_sha256 = fields.Char(
        string="Source Document SHA-256",
        compute="_compute_source_sha256",
        store=True,
        readonly=True,
    )
    certificate_sha256 = fields.Char(
        string="Completion Seal SHA-256",
        readonly=True,
        copy=False,
    )
    expires_on = fields.Date(string="Valid Until")
    sent_at = fields.Datetime(readonly=True, copy=False)
    completed_at = fields.Datetime(readonly=True, copy=False)
    note = fields.Text(string="Message to Signers")
    signer_ids = fields.One2many(
        comodel_name="complete.sign.signer",
        inverse_name="request_id",
        string="Signers",
    )
    event_ids = fields.One2many(
        comodel_name="complete.sign.event",
        inverse_name="request_id",
        string="Audit Trail",
        readonly=True,
    )
    signed_count = fields.Integer(compute="_compute_progress", store=True)
    total_signers = fields.Integer(compute="_compute_progress", store=True)

    @api.depends("document_data")
    def _compute_source_sha256(self):
        for req in self:
            req.source_sha256 = compute_binary_sha256(req.document_data)

    @api.depends("signer_ids.state")
    def _compute_progress(self):
        for req in self:
            req.total_signers = len(req.signer_ids)
            req.signed_count = len(req.signer_ids.filtered(lambda s: s.state == "signed"))

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("reference", "New") == "New":
                vals["reference"] = seq_model.next_by_code("complete.sign.request") or "SGN/00001"
        records = super().create(vals_list)
        for rec in records:
            rec._record_audit_event("created", self.env.user.name, self.env.user.email or "")
        return records

    def _record_audit_event(
        self,
        event_type: str,
        actor_name: str,
        actor_email: str = "",
        ip_address: str = "127.0.0.1",
        note: str = "",
    ):
        self.ensure_one()
        now = fields.Datetime.now()
        prev_hash = self.event_ids[-1].event_hash if self.event_ids else self.source_sha256 or ""
        payload = (
            f"{prev_hash}|{self.reference}|{event_type}|"
            f"{actor_email}|{now.isoformat()}|{note}"
        )
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.env["complete.sign.event"].sudo().create(
            {
                "request_id": self.id,
                "event_type": event_type,
                "actor_name": actor_name,
                "actor_email": actor_email,
                "ip_address": ip_address,
                "occurred_at": now,
                "event_hash": digest,
                "note": note,
            }
        )

    def _compute_seal_digest(self) -> str:
        self.ensure_one()
        parts = [self.source_sha256 or ""]
        for signer in self.signer_ids.sorted(key=lambda s: (s.sequence, s.id)):
            parts.append(f"{signer.signer_email}:{signer.signature_hash or ''}")
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def action_send(self):
        for req in self:
            if req.state != "draft":
                raise UserError(self.env._("Only draft signature requests can be sent."))
            if not req.document_data:
                raise UserError(self.env._("Attach a document before sending '%s'.", req.subject))
            if not req.signer_ids:
                raise UserError(self.env._("Add at least one signer before sending."))
            for signer in req.signer_ids:
                if not signer.partner_id and not signer.signer_email:
                    raise UserError(self.env._("Every signer must have a partner or email."))
            ordered = req.signer_ids.sorted(key=lambda s: (s.sequence, s.id))
            for idx, signer in enumerate(ordered):
                token = signer.access_token or secrets.token_urlsafe(32)
                state = "pending" if (req.routing_mode == "parallel" or idx == 0) else "waiting"
                signer.write({"access_token": token, "state": state})
            validity = req.template_id.validity_days if req.template_id else 14
            expires = req.expires_on or (fields.Date.today() + timedelta(days=max(1, validity)))
            req.write(
                {
                    "state": "sent",
                    "sent_at": fields.Datetime.now(),
                    "expires_on": expires,
                }
            )
            req._record_audit_event("sent", self.env.user.name, self.env.user.email or "")
            req.message_post(
                body=self.env._(
                    "Signature request sent to %s participant(s) (SHA-256: %s).",
                    len(ordered),
                    req.source_sha256[:16],
                )
            )
        return True

    def action_cancel(self):
        for req in self:
            if req.state == "signed":
                raise UserError(self.env._("Completed signature requests cannot be cancelled."))
            req.write({"state": "cancelled"})
            req._record_audit_event("cancelled", self.env.user.name, self.env.user.email or "")
        return True

    def action_reset_draft(self):
        for req in self:
            if req.state not in ("cancelled", "refused", "expired"):
                raise UserError(
                    self.env._("Only cancelled, declined, or expired requests can be reset.")
                )
            req.signer_ids.write(
                {
                    "state": "waiting",
                    "signed_at": False,
                    "signature_payload": False,
                    "signature_hash": False,
                    "refusal_reason": False,
                }
            )
            req.write({"state": "draft", "certificate_sha256": False, "completed_at": False})
        return True

    def action_verify_integrity(self) -> bool:
        """Verify document hash and final completion seal against tampering."""
        self.ensure_one()
        current_doc_hash = compute_binary_sha256(self.document_data)
        if not current_doc_hash or current_doc_hash != self.source_sha256:
            raise ValidationError(self.env._("Document SHA-256 mismatch detected!"))
        if self.state == "signed":
            expected_seal = self._compute_seal_digest()
            if expected_seal != self.certificate_sha256:
                raise ValidationError(self.env._("Completion seal SHA-256 mismatch detected!"))
        return True

    @api.model
    def action_check_expirations(self):
        today = fields.Date.today()
        overdue = self.search([("state", "=", "sent"), ("expires_on", "<", today)])
        for req in overdue:
            req.write({"state": "expired"})
            req._record_audit_event("expired", "System", "", note="Validity date elapsed")
        return len(overdue)


class CompleteSignSigner(models.Model):
    _name = "complete.sign.signer"
    _description = "Signature Request Participant"
    _order = "sequence, id"

    request_id = fields.Many2one(
        comodel_name="complete.sign.request",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    role_id = fields.Many2one(comodel_name="complete.sign.role", string="Role")
    partner_id = fields.Many2one(comodel_name="res.partner", string="Signer")
    signer_email = fields.Char(
        string="Email",
        compute="_compute_signer_email",
        store=True,
        readonly=False,
    )
    access_token = fields.Char(readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ("waiting", "Queued"),
            ("pending", "Awaiting Signature"),
            ("signed", "Signed"),
            ("refused", "Declined"),
        ],
        default="waiting",
        required=True,
        readonly=True,
    )
    signed_at = fields.Datetime(readonly=True, copy=False)
    signature_payload = fields.Char(string="Signature Value", copy=False)
    signature_hash = fields.Char(string="Signature SHA-256", readonly=True, copy=False)
    signer_ip = fields.Char(string="IP Address", readonly=True, copy=False)
    refusal_reason = fields.Text(readonly=True, copy=False)

    @api.depends("partner_id.email")
    def _compute_signer_email(self):
        for signer in self:
            if signer.partner_id and signer.partner_id.email and not signer.signer_email:
                signer.signer_email = signer.partner_id.email

    def action_sign(self, signature_payload: str | None = None, signer_ip: str = "127.0.0.1"):
        self.ensure_one()
        req = self.request_id
        if req.state != "sent":
            raise UserError(
                self.env._("Signature request '%s' is not open for signing.", req.subject)
            )
        if self.state != "pending":
            raise UserError(
                self.env._(
                    "Participant '%s' is not currently awaiting signature.",
                    self.display_name,
                )
            )
        raw_payload = signature_payload or self.signature_payload or self.partner_id.name or ""
        payload = raw_payload.strip()
        if not payload:
            raise UserError(self.env._("A signature payload is required to sign."))
        now = fields.Datetime.now()
        raw = f"{req.source_sha256}|{self.signer_email or ''}|{now.isoformat()}|{payload}"
        sig_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        self.write(
            {
                "state": "signed",
                "signed_at": now,
                "signature_payload": payload,
                "signature_hash": sig_hash,
                "signer_ip": signer_ip,
            }
        )
        actor = self.partner_id.name or self.signer_email or "Signer"
        req._record_audit_event(
            "signed",
            actor,
            self.signer_email or "",
            ip_address=signer_ip,
            note=f"sig:{sig_hash[:16]}",
        )
        # Advance sequential queue or complete request
        remaining = req.signer_ids.filtered(lambda s: s.state != "signed")
        if not remaining:
            seal = req._compute_seal_digest()
            req.write(
                {
                    "state": "signed",
                    "completed_at": now,
                    "certificate_sha256": seal,
                }
            )
            req._record_audit_event("completed", "System", "", note=f"seal:{seal[:16]}")
            req.message_post(
                body=self.env._(
                    "All participants signed. Completion seal SHA-256: %s.",
                    seal[:16],
                )
            )
        elif req.routing_mode == "sequential":
            next_waiting = remaining.filtered(lambda s: s.state == "waiting").sorted(
                key=lambda s: (s.sequence, s.id)
            )[:1]
            if next_waiting:
                next_waiting.write({"state": "pending"})
        return True

    def action_refuse(self, reason: str, signer_ip: str = "127.0.0.1"):
        self.ensure_one()
        req = self.request_id
        if req.state != "sent":
            raise UserError(self.env._("Only active signature requests can be declined."))
        if not (reason or "").strip():
            raise UserError(self.env._("Provide a reason when declining a signature request."))
        self.write(
            {
                "state": "refused",
                "refusal_reason": reason.strip(),
                "signer_ip": signer_ip,
            }
        )
        req.write({"state": "refused"})
        actor = self.partner_id.name or self.signer_email or "Signer"
        req._record_audit_event(
            "refused",
            actor,
            self.signer_email or "",
            ip_address=signer_ip,
            note=reason.strip(),
        )
        req.message_post(
            body=self.env._(
                "Declined by %(actor)s: %(reason)s",
                actor=actor,
                reason=reason.strip(),
            )
        )
        return True


class CompleteSignEvent(models.Model):
    _name = "complete.sign.event"
    _description = "Signature Cryptographic Audit Event"
    _order = "id asc"

    request_id = fields.Many2one(
        comodel_name="complete.sign.request",
        required=True,
        ondelete="cascade",
        index=True,
    )
    event_type = fields.Selection(
        selection=[
            ("created", "Created"),
            ("sent", "Sent"),
            ("signed", "Signed"),
            ("completed", "Completed & Sealed"),
            ("refused", "Declined"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        readonly=True,
    )
    actor_name = fields.Char(readonly=True)
    actor_email = fields.Char(readonly=True)
    ip_address = fields.Char(readonly=True)
    occurred_at = fields.Datetime(required=True, readonly=True)
    event_hash = fields.Char(string="Chained SHA-256", readonly=True)
    note = fields.Char(readonly=True)

    def unlink(self):
        if not self.env.su:
            raise UserError(self.env._("Signature audit trail entries cannot be deleted."))
        return super().unlink()
