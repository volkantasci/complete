# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import hashlib
import hmac
import logging
import random
import time
import uuid
from datetime import timedelta

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date

from .sign_pdf_utils import (
    apply_company_cryptographic_seal,
    as_decoded_binary,
    as_raw_bytes,
    build_items_overlay_pdf,
    merge_overlay_incremental,
)

_logger = logging.getLogger(__name__)


def _client_ip(env) -> str:
    try:
        from odoo.http import request

        if request and getattr(request, "httprequest", None):
            return request.httprequest.remote_addr or "0.0.0.0"
    except Exception:
        pass
    return "0.0.0.0"


class SignRequest(models.Model):
    _name = "sign.request"
    _description = "Signature Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "reference"
    _order = "create_date desc, id desc"

    template_id = fields.Many2one(
        "sign.template",
        string="Template",
        required=True,
        index=True,
        ondelete="restrict",
    )
    subject = fields.Char(string="Subject")
    reference = fields.Char(string="Document Name", required=True)
    reference_doc = fields.Reference(
        selection="_selection_reference_doc",
        string="Linked To",
        index="btree_not_null",
    )
    access_token = fields.Char(
        string="Security Token",
        required=True,
        default=lambda self: str(uuid.uuid4()),
        readonly=True,
        copy=False,
    )
    share_link = fields.Char(string="Share Link", compute="_compute_share_link")
    is_shared = fields.Boolean(
        string="Shared",
        compute="_compute_is_shared",
        inverse="_inverse_is_shared",
    )
    request_item_ids = fields.One2many(
        "sign.request.item",
        "sign_request_id",
        string="Signers",
        copy=True,
    )
    state = fields.Selection(
        [
            ("shared", "Shared"),
            ("scheduled", "Scheduled"),
            ("sent", "To Sign"),
            ("signed", "Signed"),
            ("canceled", "Cancelled"),
            ("expired", "Expired"),
        ],
        string="Status",
        default="sent",
        tracking=True,
        index=True,
    )
    template_document_ids = fields.Many2many(
        "sign.document",
        string="Documents",
        compute="_compute_template_document_ids",
    )
    request_document_ids = fields.One2many(
        "sign.request.document",
        "sign_request_id",
        string="Request Documents",
    )
    nb_wait = fields.Integer(string="Pending Signers", compute="_compute_signer_counts", store=True)
    nb_closed = fields.Integer(
        string="Completed Signers", compute="_compute_signer_counts", store=True
    )
    nb_total = fields.Integer(string="Total Signers", compute="_compute_signer_counts", store=True)
    progress = fields.Char(string="Progress", compute="_compute_progress")
    start_sign = fields.Boolean(string="Signing Started", compute="_compute_progress")
    integrity = fields.Boolean(
        string="Integrity",
        compute="_compute_integrity",
        compute_sudo=True,
    )
    active = fields.Boolean(default=True)
    favorited_ids = fields.Many2many(
        "res.users",
        "sign_request_favorited_users_rel",
        "request_id",
        "user_id",
        string="Favorited Users",
    )
    is_favorite = fields.Boolean(
        string="Favorite",
        compute="_compute_is_favorite",
        inverse="_inverse_is_favorite",
    )
    color = fields.Integer(string="Color")
    request_item_infos = fields.Json(
        string="Signer Infos",
        compute="_compute_request_item_infos",
    )
    last_action_date = fields.Datetime(
        string="Last Action Date", compute="_compute_last_action_date"
    )
    completion_date = fields.Date(string="Completed on")
    validity = fields.Date(string="Valid Until")
    last_reminder = fields.Date(string="Last Reminder")
    scheduled_date = fields.Datetime(string="Scheduled Date")
    communication_company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        ondelete="set null",
    )
    sign_log_ids = fields.One2many("sign.log", "sign_request_id", string="Activity Logs")
    template_tags = fields.Many2many("sign.template.tag", string="Tags")
    cc_partner_ids = fields.Many2many(
        "res.partner",
        string="Contacts in copy",
        compute="_compute_cc_partner_ids",
        inverse="_inverse_cc_partner_ids",
    )
    message = fields.Html(string="Message")
    message_cc = fields.Html(string="CC Message")
    attachment_ids = fields.Many2many(
        "ir.attachment",
        "sign_request_attachment_rel",
        "sign_request_id",
        "attachment_id",
        string="Attachments",
    )
    completed_document_attachment_ids = fields.Many2many(
        "ir.attachment",
        "sign_request_completed_document_rel",
        "sign_request_id",
        "attachment_id",
        string="Completed Documents",
    )
    need_my_signature = fields.Boolean(
        string="Need My Signature",
        compute="_compute_need_my_signature",
        search="_search_need_my_signature",
    )
    reminder_enabled = fields.Boolean(string="Reminder", default=False)
    reminder = fields.Integer(string="Reminder Interval (days)", default=7)
    certificate_reference = fields.Boolean(
        string="Hide certificate key on pages",
        default=False,
    )
    send_channel = fields.Selection(
        [("email", "Email"), ("shared", "Shared Link")],
        string="Channel",
        default="email",
        required=True,
    )
    sign_activity_ids = fields.One2many(
        "mail.activity",
        "sign_request_id",
        string="Linked Activities",
    )

    @api.model
    def _selection_reference_doc(self):
        models_recs = (
            self.env["ir.model"]
            .sudo()
            .search([("is_mail_thread", "=", True), ("model", "!=", "sign.request")])
        )
        return [(m.model, m.name) for m in models_recs]

    @api.depends("state", "request_item_ids.access_token")
    def _compute_share_link(self):
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        for rec in self:
            if rec.state == "shared" and rec.request_item_ids:
                tok = rec.request_item_ids[:1].sudo().access_token
                rec.share_link = f"{base_url}/sign/document/mail/{rec.id}/{tok}"
            else:
                rec.share_link = False

    @api.depends("state")
    def _compute_is_shared(self):
        for rec in self:
            rec.is_shared = rec.state == "shared"

    def _inverse_is_shared(self):
        for rec in self:
            if not rec.is_shared and rec.state == "shared":
                rec.unlink()

    @api.depends("template_id.document_ids")
    def _compute_template_document_ids(self):
        for rec in self:
            rec.template_document_ids = rec.template_id.document_ids

    @api.depends("request_item_ids.state")
    def _compute_signer_counts(self):
        for rec in self:
            items = rec.request_item_ids
            rec.nb_total = len(items)
            rec.nb_closed = len(items.filtered(lambda i: i.state == "completed"))
            rec.nb_wait = len(items.filtered(lambda i: i.state == "sent"))

    @api.depends("nb_closed", "nb_total")
    def _compute_progress(self):
        for rec in self:
            rec.progress = f"{rec.nb_closed} / {rec.nb_total}"
            rec.start_sign = rec.nb_closed > 0

    @api.depends("sign_log_ids", "sign_log_ids.log_hash", "request_item_ids.sign_item_value_ids")
    def _compute_integrity(self):
        for rec in self:
            rec.integrity = rec.sign_log_ids._check_document_integrity()

    @api.depends("favorited_ids")
    def _compute_is_favorite(self):
        uid = self.env.uid
        for rec in self:
            rec.is_favorite = uid in rec.favorited_ids.ids

    def _inverse_is_favorite(self):
        for rec in self:
            if rec.is_favorite:
                rec.favorited_ids = [(4, self.env.uid)]
            else:
                rec.favorited_ids = [(3, self.env.uid)]

    @api.depends(
        "request_item_ids.partner_id",
        "request_item_ids.state",
        "request_item_ids.signing_date",
        "request_item_ids.role_id",
        "state",
    )
    def _compute_request_item_infos(self):
        for rec in self:
            infos = []
            for ri in rec.request_item_ids:
                date_str = (
                    format_date(self.env, ri.signing_date, date_format="MM/dd/yyyy")
                    if ri.signing_date
                    else ""
                )
                infos.append(
                    {
                        "id": ri.id,
                        "partner_name": ri.partner_id.name if ri.partner_id else _("Public User"),
                        "role_name": ri.role_id.name if ri.role_id else "",
                        "state": ri.state,
                        "signing_date": date_str,
                        "mail_sent_order": ri.mail_sent_order,
                        "is_mail_sent": ri.is_mail_sent,
                    }
                )
            rec.request_item_infos = infos

    @api.depends("sign_log_ids.log_date", "write_date")
    def _compute_last_action_date(self):
        for rec in self:
            latest = rec.sign_log_ids.sorted(key=lambda entry: entry.log_date or rec.create_date)[
                -1:
            ]
            rec.last_action_date = latest.log_date if latest else rec.write_date

    @api.depends("message_partner_ids", "request_item_ids.partner_id")
    def _compute_cc_partner_ids(self):
        for rec in self:
            signer_partners = rec.request_item_ids.mapped("partner_id")
            rec.cc_partner_ids = rec.message_partner_ids - signer_partners

    def _inverse_cc_partner_ids(self):
        for rec in self:
            signer_partners = rec.request_item_ids.mapped("partner_id")
            desired = (rec.cc_partner_ids | signer_partners).ids
            existing = rec.message_partner_ids.ids
            to_add = [pid for pid in desired if pid not in existing]
            to_rem = [
                pid for pid in existing if pid not in desired and pid not in signer_partners.ids
            ]
            if to_add:
                rec.message_subscribe(partner_ids=to_add)
            if to_rem:
                rec.message_unsubscribe(partner_ids=to_rem)

    def _compute_need_my_signature(self):
        my_partner = self.env.user.partner_id
        for rec in self:
            rec.need_my_signature = rec.state == "sent" and bool(
                rec.request_item_ids.filtered(
                    lambda ri: (
                        ri.state == "sent" and ri.partner_id == my_partner and ri.is_mail_sent
                    )
                )
            )

    def _search_need_my_signature(self, operator, value):
        my_partner = self.env.user.partner_id
        want = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        items = (
            self.env["sign.request.item"]
            .sudo()
            .search(
                [
                    ("partner_id", "=", my_partner.id),
                    ("state", "=", "sent"),
                    ("is_mail_sent", "=", True),
                    ("sign_request_id.state", "=", "sent"),
                ]
            )
        )
        req_ids = items.mapped("sign_request_id").ids
        return [("id", "in", req_ids)] if want else [("id", "not in", req_ids)]

    @api.constrains("reminder_enabled", "reminder")
    def _check_reminder_days(self):
        for rec in self:
            if rec.reminder_enabled and (rec.reminder <= 0 or rec.reminder > 365):
                raise ValidationError(_("Reminder interval must be between 1 and 365 days."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("request_item_ids"):
                raise ValidationError(_("A signature request requires at least one signer."))
            tpl = self.env["sign.template"].browse(vals.get("template_id"))
            if tpl.exists():
                for item in tpl.sign_item_ids.filtered(
                    lambda i: i.type_id.item_type == "selection" and not i.option_ids
                ):
                    raise ValidationError(
                        _(
                            "Selection field '%s' has no choices configured. "
                            "Add at least one option before sending.",
                            item.name or item.type_id.name,
                        )
                    )
                if not vals.get("template_tags") and tpl.tag_ids:
                    vals["template_tags"] = [(6, 0, tpl.tag_ids.ids)]
                if not vals.get("reference"):
                    vals["reference"] = tpl.name
            if vals.get("scheduled_date") and vals.get("state") != "shared":
                vals["state"] = "scheduled"
        records = super().create(vals_list)
        for rec in records:
            # Subscribe signers & creator
            partner_ids = rec.request_item_ids.mapped("partner_id").ids + [
                self.env.user.partner_id.id
            ]
            rec.message_subscribe(partner_ids=list(set(partner_ids)))
            # Create initial audit log entry (SHA-256 of first PDF bytes)
            self.env["sign.log"].sudo().create(
                {
                    "sign_request_id": rec.id,
                    "partner_id": self.env.user.partner_id.id,
                    "user_id": self.env.uid,
                    "action": "create",
                    "request_state": rec.state,
                    "ip": _client_ip(self.env),
                }
            )
            # Pre-populate read-only (constant) items
            rec._populate_constant_items()
            if rec.state == "sent" and not self.env.context.get("no_sign_mail"):
                rec.send_signature_accesses()
        return records

    def write(self, vals):
        if vals.get("active") is False:
            active_sent = self.filtered(lambda r: r.state == "sent")
            if active_sent:
                active_sent.cancel()
        if "validity" in vals and vals["validity"]:
            new_val = fields.Date.to_date(vals["validity"])
            today = fields.Date.context_today(self)
            if new_val and new_val < today and self.filtered(lambda r: r.state == "sent"):
                vals = dict(vals, state="expired")
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_signed(self):
        for rec in self:
            if rec.state == "signed":
                raise UserError(
                    _(
                        "Completed signature request '%s' cannot be deleted for audit retention. "
                        "Archive it instead.",
                        rec.reference,
                    )
                )
        # Allow cascading audit log cleanup only when deleting non-signed requests
        self.mapped("sign_log_ids").sudo().with_context(sign_allow_cascade_unlink=True).unlink()

    def _populate_constant_items(self):
        self.ensure_one()
        constant_items = self.template_id.sign_item_ids.filtered("constant")
        if not constant_items:
            return
        val_model = self.env["sign.request.item.value"].sudo()
        for item in constant_items:
            ri = self.request_item_ids.filtered(lambda x, r=item.responsible_id: x.role_id == r)[:1]
            if ri and item.name:
                val_model.create(
                    {
                        "sign_request_item_id": ri.id,
                        "sign_item_id": item.id,
                        "value": item.name,
                    }
                )

    def _get_next_pending_batch(self):
        self.ensure_one()
        pending = self.request_item_ids.filtered(lambda i: i.state == "sent")
        if not pending:
            return pending
        min_order = min(pending.mapped("mail_sent_order") or [1])
        return pending.filtered(lambda i: i.mail_sent_order == min_order)

    def send_signature_accesses(self, user_id=None, force_send=True):
        """Dispatch invitation emails to the lowest unsigned ``mail_sent_order`` batch (R4)."""
        for rec in self:
            if rec.state not in ("sent", "scheduled"):
                continue
            batch = rec._get_next_pending_batch()
            if batch:
                batch.send_signature_accesses(user_id=user_id, force_send=force_send)
                rec.sudo().write({"last_reminder": fields.Date.context_today(rec)})
        return True

    @api.model
    def _get_mail_scheduler_cron(self):
        """Return the mail queue manager cron when installed and still present (R16)."""
        cron = self.env.ref("mail.ir_cron_mail_scheduler_action", raise_if_not_found=False)
        if cron and cron.exists():
            return cron.sudo()
        return False

    def _trigger_mail_scheduler(self):
        """Wake the mail queue manager for queued outgoing mails; silent when absent (R16)."""
        cron = self._get_mail_scheduler_cron()
        if cron:
            cron._trigger()
        return bool(cron)

    def action_send(self):
        """Action triggered by list/form Reminder buttons."""
        self.send_signature_accesses()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Reminder Sent"),
                "message": _("Signature invitations have been dispatched to pending signers."),
                "type": "success",
                "sticky": False,
            },
        }

    def action_cancel(self):
        return self.cancel()

    def cancel(self):
        for rec in self:
            if rec.state == "signed":
                raise UserError(_("Signed requests cannot be cancelled."))
            rec.sudo().write(
                {
                    "state": "canceled",
                    "access_token": str(uuid.uuid4()),
                }
            )
            for ri in rec.request_item_ids.filtered(lambda i: i.state == "sent"):
                ri.sudo().write(
                    {
                        "state": "canceled",
                        "access_token": str(uuid.uuid4()),
                        "signing_date": fields.Date.context_today(rec),
                    }
                )
            rec.sign_activity_ids.sudo().unlink()
            rec.request_document_ids.sudo().unlink()
            self.env["sign.log"].sudo().create(
                {
                    "sign_request_id": rec.id,
                    "partner_id": self.env.user.partner_id.id,
                    "user_id": self.env.uid,
                    "action": "cancel",
                    "request_state": "canceled",
                    "ip": _client_ip(self.env),
                }
            )
        return True

    def toggle_favorited(self):
        for rec in self:
            if self.env.uid in rec.favorited_ids.ids:
                rec.favorited_ids = [(3, self.env.uid)]
            else:
                rec.favorited_ids = [(4, self.env.uid)]
        return True

    def action_save_as_template(self):
        self.ensure_one()
        tpl = self.template_id
        tpl.sudo().write({"active": True, "is_one_time_request": False})
        return tpl.go_to_custom_template()

    def go_to_document(self):
        self.ensure_one()
        my_item = self.request_item_ids.filtered(
            lambda ri: ri.partner_id == self.env.user.partner_id
        )[:1]
        token = my_item.sudo().access_token if my_item else self.sudo().access_token
        return {
            "name": self.reference,
            "type": "ir.actions.client",
            "tag": "sign.Document",
            "context": {
                "id": self.id,
                "token": token,
                "sign_token": my_item.sudo().access_token if my_item else False,
                "state": self.state,
            },
        }

    def go_to_signable_document(self, request_items=None):
        self.ensure_one()
        ri = (
            request_items[:1]
            if request_items
            else self.request_item_ids.filtered(
                lambda x: x.state == "sent" and x.partner_id == self.env.user.partner_id
            )[:1]
            or self.request_item_ids.filtered(lambda x: x.state == "sent")[:1]
        )
        if not ri:
            return self.go_to_document()
        return {
            "name": self.reference,
            "type": "ir.actions.client",
            "tag": "sign.SignableDocument",
            "context": {
                "id": self.id,
                "token": ri.sudo().access_token,
                "state": self.state,
            },
        }

    def get_sign_request_documents(self):
        self.ensure_one()
        docs = self.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        return [{"id": d.id, "name": d.name, "num_pages": d.num_pages} for d in docs]

    def get_close_values(self):
        self.ensure_one()
        return {
            "label": self.template_id.redirect_url_text or _("Close"),
            "url": self.template_id.redirect_url or "",
        }

    def action_open_details(self):
        self.ensure_one()
        return {
            "name": self.reference,
            "type": "ir.actions.act_window",
            "res_model": "sign.request",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    def action_download_completed(self):
        self.ensure_one()
        kind = "completed" if self.state == "signed" else "origin"
        return {
            "type": "ir.actions.act_url",
            "url": f"/sign/download/{self.id}/{self.sudo().access_token}/{kind}",
            "target": "self",
        }

    def action_download_certificate(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/sign/download/{self.id}/{self.sudo().access_token}/log",
            "target": "self",
        }

    def action_batch_download(self):
        ids_csv = ",".join(str(i) for i in self.ids)
        return {
            "type": "ir.actions.act_url",
            "url": f"/sign/download/zip/{ids_csv}",
            "target": "self",
        }

    def _sign(self):
        """Finalize request once every signer item has completed signing (R5, R7)."""
        for rec in self.sudo():
            if rec.state == "signed":
                continue
            if any(ri.state != "completed" for ri in rec.request_item_ids):
                # Trigger next sequential signing batch if applicable. The new
                # batch invitations are queued (no SMTP wait) and the mail queue
                # manager is woken up when it exists in the database (R16).
                rec.send_signature_accesses(force_send=False)
                rec._trigger_mail_scheduler()
                continue
            rec.write(
                {
                    "state": "signed",
                    "completion_date": fields.Date.context_today(rec),
                }
            )
            rec._generate_completed_documents()
            rec._apply_auto_write_fields()
            rec._attach_completed_to_reference_doc()
            rec.sign_activity_ids.sudo().action_feedback(feedback=_("Signature completed"))
            rec._send_completed_document()

    def _refuse(self, refuser_partner, refusal_reason=""):
        self.ensure_one()
        req = self.sudo()
        req.write(
            {
                "state": "canceled",
                "access_token": str(uuid.uuid4()),
            }
        )
        for ri in req.request_item_ids.filtered(lambda i: i.state == "sent"):
            ri.write(
                {
                    "state": "canceled",
                    "access_token": str(uuid.uuid4()),
                    "signing_date": fields.Date.context_today(req),
                }
            )
        self.env["sign.log"].sudo().create(
            {
                "sign_request_id": req.id,
                "partner_id": refuser_partner.id if refuser_partner else False,
                "user_id": self.env.uid,
                "action": "refuse",
                "request_state": "refused",
                "ip": _client_ip(self.env),
            }
        )
        req.sign_activity_ids.sudo().unlink()
        req.message_post(
            body=_("Refused by %s. Reason: %s")
            % (
                refuser_partner.name if refuser_partner else _("Signer"),
                refusal_reason or _("No reason given"),
            )
        )
        req._send_refusal_notification(refuser_partner, refusal_reason)

    def _ensure_request_documents(self):
        self.ensure_one()
        doc_model = self.env["sign.request.document"].sudo()
        docs = self.template_id.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        result = doc_model.browse()
        for doc in docs:
            rd = doc_model.search(
                [("sign_request_id", "=", self.id), ("document_id", "=", doc.id)], limit=1
            )
            if not rd:
                rd = doc_model.create(
                    {
                        "sign_request_id": self.id,
                        "document_id": doc.id,
                        "file": base64.b64encode(as_raw_bytes(doc.attachment_id.raw)).decode(
                            "ascii"
                        ),
                        "state": "in_progress",
                    }
                )
            result |= rd
        return result

    def _generate_completed_documents(self):
        """Stamp all completed items, add log hash overlay & cryptographic seal, and build Cert."""
        self.ensure_one()
        req = self.sudo()
        rds = req._ensure_request_documents()
        rds._finalize_documents()
        attachments = self.env["ir.attachment"].sudo()
        for rd in rds:
            raw_pdf = as_decoded_binary(rd.file)
            att = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": rd.document_id.name or f"{req.reference}.pdf",
                        "raw": raw_pdf,
                        "mimetype": "application/pdf",
                        "res_model": "sign.request",
                        "res_id": req.id,
                    }
                )
            )
            attachments |= att
        # Generate QWeb PDF Certificate of Completion as public user (prevents internal leaks)
        cert_pdf = req._render_certificate_pdf()
        if cert_pdf:
            cert_att = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": f"Certificate_{req.reference}.pdf",
                        "raw": cert_pdf,
                        "mimetype": "application/pdf",
                        "res_model": "sign.request",
                        "res_id": req.id,
                    }
                )
            )
            attachments |= cert_att
        req.write({"completed_document_attachment_ids": [(6, 0, attachments.ids)]})
        return attachments

    def _render_certificate_pdf(self):
        self.ensure_one()
        try:
            report_action = self.env.ref("sign.action_sign_request_certificate", False)
            if report_action:
                pdf_bytes, _fmt = (
                    self.env["ir.actions.report"]
                    .sudo()
                    ._render_qweb_pdf(report_action.report_name, res_ids=[self.id])
                )
                return pdf_bytes
        except Exception:
            _logger.warning(
                "Certificate PDF rendering failed for sign.request %s", self.id, exc_info=True
            )
        return b""

    def _get_linked_record_action(self):
        self.ensure_one()
        ref = self.reference_doc
        if not ref or not ref.exists():
            return False
        # Prefer contextual window actions bound to the linked record's form,
        # ignoring actions whose context or domain depends on the active record
        # id so a list filtered by the current record is never picked (R19).
        model_rec = (
            self.env["ir.model"].sudo().search([("model", "=", ref._name)], limit=1)
        )
        candidates = self.env["ir.actions.act_window"].sudo()
        if model_rec:
            candidates = candidates.search(
                [
                    ("binding_model_id", "=", model_rec.id),
                    ("binding_view_types", "ilike", "form"),
                    ("context", "not ilike", "active_id"),
                    "|",
                    ("domain", "=", False),
                    ("domain", "not ilike", "active_id"),
                ],
                order="id asc",
                limit=1,
            )
        if candidates:
            action = candidates._get_action_dict()
            action.update(
                {
                    "res_id": ref.id,
                    "view_mode": "form",
                    "views": [(False, "form")],
                }
            )
            return action
        return {
            "type": "ir.actions.act_window",
            "res_model": ref._name,
            "res_id": ref.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def _attach_completed_to_reference_doc(self):
        self.ensure_one()
        ref = self.reference_doc
        if not ref or not ref.exists():
            return
        for att in self.completed_document_attachment_ids:
            att.sudo().with_context(no_document=True).copy(
                {"res_model": ref._name, "res_id": ref.id}
            )
        if hasattr(ref, "message_post"):
            ref.sudo().message_post(
                body=_("Signed document '%s' has been completed and attached.", self.reference)
            )

    def _apply_auto_write_fields(self):
        """Two-way auto-field sync using sender's permissions inside per-record savepoints (R5)."""
        self.ensure_one()
        sender = self.create_uid or self.env.user
        env_sender = self.env(user=sender)
        for ri in self.request_item_ids.filtered(lambda i: i.state == "completed"):
            for iv in ri.sign_item_value_ids:
                itype = iv.sign_item_id.type_id.sudo()
                if not (itype.auto_write and itype.model_id and itype.auto_field):
                    continue
                if itype.auto_field == "stamp":
                    continue
                target_model = itype.model_id.model
                target_rec = False
                if target_model == "res.partner" and ri.partner_id:
                    target_rec = env_sender["res.partner"].browse(ri.partner_id.id)
                elif self.reference_doc and self.reference_doc._name == target_model:
                    target_rec = env_sender[target_model].browse(self.reference_doc.id)
                if not target_rec or not target_rec.exists():
                    continue
                parts = itype.auto_field.split(".")
                cur = target_rec
                leaf_field = parts[-1]
                try:
                    with self.env.cr.savepoint():
                        for seg in parts[:-1]:
                            cur = getattr(cur, seg, False)
                            if not cur or len(cur) != 1:
                                cur = False
                                break
                        if not cur or leaf_field not in cur._fields:
                            continue
                        fobj = cur._fields[leaf_field]
                        if fobj.type in ("one2many", "many2many"):
                            continue
                        old_val = getattr(cur, leaf_field, False)
                        parsed = ri._parse_auto_field_value(fobj, iv.value)
                        if parsed is None or parsed == old_val:
                            continue
                        cur.write({leaf_field: parsed})
                        note = _(
                            "Updated %(field)s on %(model)s: %(old)s → %(new)s",
                            field=fobj.string or leaf_field,
                            model=cur.display_name,
                            old=old_val or "—",
                            new=parsed,
                        )
                        self.sudo().message_post(body=note)
                        if hasattr(cur, "message_post"):
                            cur.sudo().message_post(
                                body=_(
                                    "Updated %(field)s from signed document '%(doc)s': "
                                    "%(old)s → %(new)s",
                                    field=fobj.string or leaf_field,
                                    doc=self.reference,
                                    old=old_val or "—",
                                    new=parsed,
                                )
                            )
                except (AccessError, UserError, ValidationError, ValueError) as exc:
                    self.sudo().message_post(
                        body=_(
                            "Could not sync field '%(field)s' back to %(rec)s: %(err)s",
                            field=itype.auto_field,
                            rec=target_rec.sudo().display_name,
                            err=str(exc),
                        )
                    )

    def _send_refusal_notification(self, refuser_partner, refusal_reason=""):
        self.ensure_one()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        recipients = (self.request_item_ids.mapped("partner_id") | self.cc_partner_ids).filtered(
            "email"
        )
        body_html = self.env["ir.qweb"]._render(
            "sign.sign_mail_refusal",
            {
                "record": self,
                "refuser_name": refuser_partner.name if refuser_partner else _("A signer"),
                "refusal_reason": refusal_reason,
                "view_link": f"{base_url}/sign/document/{self.id}/{self.sudo().access_token}",
            },
        )
        for partner in recipients:
            self.env["mail.mail"].sudo().create(
                {
                    "subject": _("Signature Refused - %s", self.reference),
                    "email_to": partner.email,
                    "body_html": body_html,
                    "auto_delete": True,
                }
            ).send()

    def _send_completed_document(self):
        self.ensure_one()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        recipients = (self.request_item_ids.mapped("partner_id") | self.cc_partner_ids).filtered(
            "email"
        )
        participants = [
            {
                "name": ri.partner_id.name if ri.partner_id else _("Signer"),
                "role": ri.role_id.name if ri.role_id else "",
                "date": format_date(self.env, ri.signing_date) if ri.signing_date else "",
                "local": not ri.access_via_link,
            }
            for ri in self.request_item_ids
        ]
        body_html = self.env["ir.qweb"]._render(
            "sign.sign_mail_completed",
            {
                "record": self,
                "participants": participants,
                "body": self.message_cc or "",
                "view_link": f"{base_url}/sign/document/{self.id}/{self.sudo().access_token}",
            },
        )
        all_att_ids = (self.completed_document_attachment_ids | self.attachment_ids).ids
        mails = self.env["mail.mail"].sudo()
        for partner in recipients:
            mails |= self.env["mail.mail"].sudo().create(
                {
                    "subject": _("Document Signed - %s", self.reference),
                    "email_to": partner.email,
                    "body_html": body_html,
                    "attachment_ids": [(6, 0, all_att_ids)],
                    "auto_delete": True,
                }
            )
        # Completion emails are queued (no inline SMTP wait) and the mail queue
        # manager is triggered once after all completed-document messages (R16).
        self._trigger_mail_scheduler()
        return mails

    @api.model
    def _cron_reminder(self):
        today = fields.Date.context_today(self)
        active_sent = self.sudo().search([("state", "=", "sent")])
        for req in active_sent:
            if req.validity and req.validity < today:
                req.write({"state": "expired"})
                continue
            if req.reminder_enabled and req.reminder > 0:
                ref_date = req.last_reminder or (
                    req.create_date.date() if req.create_date else today
                )
                if ref_date + timedelta(days=req.reminder) <= today:
                    req.send_signature_accesses()

    @api.model
    def _cron_update_state(self):
        now = fields.Datetime.now()
        due = self.sudo().search([("state", "=", "scheduled"), ("scheduled_date", "<=", now)])
        for req in due:
            req.write({"state": "sent"})
            req.send_signature_accesses()

    @api.autovacuum
    def _gc_expired_sr(self):
        today = fields.Date.context_today(self)
        expired_shared = self.sudo().search(
            [("state", "=", "shared"), ("validity", "!=", False), ("validity", "<", today)]
        )
        expired_shared.unlink()


class SignRequestItem(models.Model):
    _name = "sign.request.item"
    _description = "Signature Request Signer"
    _inherit = ["portal.mixin", "mail.track.mixin"]
    _rec_name = "partner_id"
    _order = "mail_sent_order asc, id asc"

    partner_id = fields.Many2one(
        "res.partner",
        string="Signer",
        index="btree_not_null",
        ondelete="set null",
    )
    sign_request_id = fields.Many2one(
        "sign.request",
        string="Signature Request",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sign_item_value_ids = fields.One2many(
        "sign.request.item.value",
        "sign_request_item_id",
        string="Field Values",
    )
    reference = fields.Char(related="sign_request_id.reference", string="Document", readonly=True)
    mail_sent_order = fields.Integer(string="Signing Order", default=1)
    access_token = fields.Char(
        string="Access Token",
        required=True,
        default=lambda self: str(uuid.uuid4()),
        groups="base.group_system",
        copy=False,
    )
    access_via_link = fields.Boolean(string="Accessed via Link", default=False)
    role_id = fields.Many2one(
        "sign.item.role",
        string="Role",
        required=True,
        readonly=True,
        ondelete="restrict",
    )
    sms_number = fields.Char(string="SMS Number")
    sms_token = fields.Char(string="SMS Code", groups="base.group_system")
    signed_without_extra_auth = fields.Boolean(default=False)
    signature = fields.Binary(string="Signature", attachment=True)
    frame_hash = fields.Char(string="Signer Hash", compute="_compute_frame_hash")
    signing_date = fields.Date(string="Signing Date")
    state = fields.Selection(
        [("sent", "To Sign"), ("completed", "Signed"), ("canceled", "Cancelled")],
        string="State",
        default="sent",
        required=True,
    )
    color = fields.Integer(string="Color", compute="_compute_color")
    signer_email = fields.Char(
        string="Email",
        compute="_compute_signer_email",
        inverse="_inverse_signer_email",
        store=True,
        tracking=True,
    )
    is_mail_sent = fields.Boolean(string="Invitation Sent", default=False)
    change_authorized = fields.Boolean(
        related="role_id.change_authorized",
        string="Can Delegate",
        readonly=True,
    )
    auth_method = fields.Selection(
        related="role_id.auth_method",
        string="Authentication",
        readonly=True,
    )
    latitude = fields.Float(string="Latitude", digits=(10, 7))
    longitude = fields.Float(string="Longitude", digits=(10, 7))

    @api.depends("state")
    def _compute_color(self):
        for rec in self:
            rec.color = 10 if rec.state == "completed" else 0

    @api.depends("partner_id.email")
    def _compute_signer_email(self):
        for rec in self:
            rec.signer_email = rec.partner_id.email if rec.partner_id else False

    def _inverse_signer_email(self):
        is_mgr = self.env.user.has_group("sign.group_sign_manager")
        for rec in self:
            if not is_mgr and rec.sign_request_id.create_uid != self.env.user:
                raise AccessError(
                    _(
                        "Only the request creator or a Sign Administrator may update"
                        " a signer's email."
                    )
                )
            if rec.partner_id and rec.signer_email and rec.partner_id.email != rec.signer_email:
                rec.partner_id.write({"email": rec.signer_email})

    @api.depends("signer_email", "partner_id.email")
    def _compute_frame_hash(self):
        db_uuid = self.env["ir.config_parameter"].sudo().get_str("database.uuid", "complete-sign")
        for rec in self:
            email = (rec.signer_email or (rec.partner_id and rec.partner_id.email) or "").lower()
            raw = f"{email}:{db_uuid}"
            rec.frame_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = f"/my/signature/{rec.id}"

    def _generate_expiry_link_timestamp(self):
        hours = int(
            self.env["ir.config_parameter"].sudo().get_str("sign.link_expiry_hours", "360") or 360
        )
        return int(time.time()) + hours * 3600

    def _generate_expiry_signature(self, sign_request_id, timestamp):
        secret = self.env["ir.config_parameter"].sudo().get_str("database.secret", "complete-sign")
        msg = f"{sign_request_id}:{self.id}:{self.sudo().access_token}:{timestamp}".encode()
        return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    def _validate_expiry(self, timestamp, exp_sig):
        self.ensure_one()
        if not timestamp or not exp_sig:
            return True
        try:
            ts_int = int(timestamp)
        except (TypeError, ValueError):
            return False
        if ts_int < int(time.time()):
            return False
        expected = self._generate_expiry_signature(self.sign_request_id.id, ts_int)
        return hmac.compare_digest(expected, str(exp_sig))

    def send_signature_accesses(self, user_id=None, force_send=True):
        """Send signed HMAC invitation links to each pending signer (R9)."""
        mails = self.env["mail.mail"].sudo()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        use_terms = (
            self.env["ir.config_parameter"].sudo().get_str("sign.use_sign_terms", "") == "True"
        )
        for rec in self.sudo():
            if rec.state != "sent":
                continue
            email = rec.signer_email or (rec.partner_id and rec.partner_id.email)
            if not email:
                continue
            ts = rec._generate_expiry_link_timestamp()
            exp = rec._generate_expiry_signature(rec.sign_request_id.id, ts)
            sign_link = (
                f"{base_url}/sign/document/mail/{rec.sign_request_id.id}/{rec.access_token}"
                f"?timestamp={ts}&exp={exp}"
            )
            refuse_link = f"{sign_link}&refuse_document=1"
            sender = (
                self.env["res.users"].sudo().browse(user_id)
                if user_id
                else (rec.sign_request_id.create_uid or self.env.user)
            )
            company = rec.sign_request_id.communication_company_id or self.env.company
            terms_html = ""
            terms_url = ""
            if use_terms:
                if company.sign_terms_type == "html":
                    terms_url = f"{base_url}/sign/terms"
                elif company.sign_terms:
                    terms_html = Markup("<p>%s</p>") % company.sign_terms
            body_html = self.env["ir.qweb"]._render(
                "sign.sign_mail_request",
                {
                    "record": rec.sign_request_id,
                    "sender_name": sender.name,
                    "sender_email": sender.email or "",
                    "body": rec.sign_request_id.message or "",
                    "sign_link": sign_link,
                    "refuse_link": refuse_link,
                    "validity_str": format_date(self.env, rec.sign_request_id.validity)
                    if rec.sign_request_id.validity
                    else "",
                    "terms_html": terms_html,
                    "terms_url": terms_url,
                    "signature_html": sender.signature or "",
                },
            )
            mails |= self.env["mail.mail"].sudo().create(
                {
                    "subject": rec.sign_request_id.subject
                    or _("Signature Request - %s", rec.sign_request_id.reference),
                    "email_to": email,
                    "body_html": body_html,
                    "attachment_ids": [(6, 0, rec.sign_request_id.attachment_ids.ids)],
                    "auto_delete": True,
                }
            )
            rec.write({"is_mail_sent": True})
        if mails and force_send:
            mails.send()
        return True

    def action_resend(self):
        self.send_signature_accesses()
        return True

    def _send_sms(self, phone_number):
        self.ensure_one()
        code = f"{random.randint(0, 999999):06d}"
        self.sudo().write({"sms_number": phone_number, "sms_token": code})
        try:
            self.env["sms.sms"].sudo().create(
                {
                    "number": phone_number,
                    "body": _("Your signature verification code is: %s", code),
                }
            ).send()
        except Exception:
            _logger.info("SMS gateway dispatch unavailable; verification code stored on item.")
        return True

    def _get_stamp_value(self):
        self.ensure_one()
        partner = self.partner_id
        company = (
            partner.commercial_partner_id
            if partner and partner.commercial_partner_id
            else (self.sign_request_id.communication_company_id.partner_id)
        )
        if not company:
            return ""
        parts = [company.name or ""]
        addr = ", ".join(filter(None, [company.street, company.city, company.country_id.name]))
        if addr:
            parts.append(addr)
        if company.phone:
            parts.append(company.phone)
        return "\n".join(filter(None, parts))

    def _get_auto_field_value(self, item):
        """Compute smart auto-fill value for ``item`` on this signer (R5)."""
        self.ensure_one()
        itype = item.type_id.sudo()
        if item.constant:
            return item.name or ""
        if itype.item_type == "date":
            return format_date(self.env, fields.Date.context_today(self))
        if itype.item_type == "stamp" or itype.auto_field == "stamp":
            return self._get_stamp_value()
        if itype.model_id and itype.auto_field:
            target = False
            if itype.model_id.model == "res.partner":
                target = self.partner_id
            elif (
                self.sign_request_id.reference_doc
                and self.sign_request_id.reference_doc._name == itype.model_id.model
            ):
                target = self.sign_request_id.reference_doc
            if target and target.exists():
                cur = target.sudo()
                for part in itype.auto_field.split("."):
                    if not cur or part not in cur._fields:
                        cur = False
                        break
                    cur = getattr(cur, part, False)
                if cur:
                    return cur.display_name if isinstance(cur, models.BaseModel) else str(cur)
        # Recall prior value for custom fields without a linked model
        if itype.custom and not itype.model_id and self.partner_id:
            prev = (
                self.env["sign.request.item.value"]
                .sudo()
                .search(
                    [
                        ("sign_request_item_id.partner_id", "=", self.partner_id.id),
                        ("sign_request_item_id.state", "=", "completed"),
                        ("sign_item_id.type_id", "=", itype.id),
                        ("value", "!=", False),
                    ],
                    order="id desc",
                    limit=1,
                )
            )
            if prev:
                return prev.value
        return ""

    @api.model
    def _parse_auto_field_value(self, field_obj, raw_value):
        if raw_value is None or raw_value == "":
            return None
        if field_obj.type in ("char", "text", "html"):
            return str(raw_value)
        if field_obj.type == "integer":
            return int(raw_value)
        if field_obj.type in ("float", "monetary"):
            return float(raw_value)
        if field_obj.type == "boolean":
            return str(raw_value).lower() in ("1", "true", "on", "yes")
        if field_obj.type == "date":
            return fields.Date.to_date(raw_value)
        return None

    def _fill(self, signature_values, frame_values=None):
        """Persist submitted values onto ``sign.request.item.value`` (validating read-only)."""
        self.ensure_one()
        val_model = self.env["sign.request.item.value"].sudo()
        frame_values = frame_values or {}
        role_items = self.sign_request_id.template_id.sign_item_ids.filtered(
            lambda i: i.responsible_id == self.role_id
        )
        role_map = {str(i.id): i for i in role_items}
        sig_binary = False
        for item_key, raw_val in (signature_values or {}).items():
            item = role_map.get(str(item_key))
            if not item:
                continue
            if item.constant:
                existing_const = val_model.search(
                    [("sign_request_item_id", "=", self.id), ("sign_item_id", "=", item.id)],
                    limit=1,
                )
                if existing_const and str(raw_val or "") != str(existing_const.value or ""):
                    raise ValidationError(
                        _("Field '%s' is read-only and cannot be modified.", item.name)
                    )
                continue
            existing = val_model.search(
                [("sign_request_item_id", "=", self.id), ("sign_item_id", "=", item.id)],
                limit=1,
            )
            finfo = frame_values.get(str(item_key)) or {}
            vals = {
                "value": "" if raw_val is None else str(raw_val),
                "frame_value": finfo.get("frame_value") or "",
                "frame_has_hash": bool(finfo.get("frame_has_hash")),
            }
            if existing:
                existing.write(vals)
            else:
                vals.update({"sign_request_item_id": self.id, "sign_item_id": item.id})
                val_model.create(vals)
            if item.type_id.item_type == "signature" and raw_val:
                b64_part = str(raw_val).split(",", 1)[1] if "," in str(raw_val) else str(raw_val)
                sig_binary = b64_part
        if sig_binary:
            self.sudo().write({"signature": sig_binary})

    def _sign(self, signature_values, frame_values=None):
        """Complete signing for this signer item, record audit log, and advance request."""
        self.ensure_one()
        ri = self.sudo()
        if ri.state != "sent":
            raise UserError(_("This signature link is no longer active."))
        if ri.sign_request_id.state != "sent":
            raise UserError(_("This signature request cannot be signed in its current state."))
        ri._fill(signature_values, frame_values=frame_values)
        # Validate mandatory fields for this role
        role_items = ri.sign_request_id.template_id.sign_item_ids.filtered(
            lambda i: i.responsible_id == ri.role_id and i.required and not i.constant
        )
        val_by_item = {
            iv.sign_item_id.id: (iv.value or "").strip() for iv in ri.sign_item_value_ids
        }
        checked_radio_sets = set()
        for item in role_items:
            if item.type_id.item_type == "radio" and item.radio_set_id:
                if item.radio_set_id.id in checked_radio_sets:
                    continue
                checked_radio_sets.add(item.radio_set_id.id)
                if not any(
                    val_by_item.get(r.id) in ("on", "true", "1", "yes")
                    for r in item.radio_set_id.radio_items
                ):
                    raise ValidationError(
                        _("Please select an option for all mandatory radio groups.")
                    )
            elif not val_by_item.get(item.id):
                raise ValidationError(
                    _(
                        "Mandatory field '%s' must be completed before signing.",
                        item.name or item.type_id.name,
                    )
                )

        ri.write(
            {
                "state": "completed",
                "signing_date": fields.Date.context_today(ri),
            }
        )
        self.env["sign.log"].sudo().create(
            {
                "sign_request_id": ri.sign_request_id.id,
                "sign_request_item_id": ri.id,
                "partner_id": ri.partner_id.id if ri.partner_id else False,
                "user_id": self.env.uid,
                "action": "sign",
                "request_state": "signed"
                if all(x.state == "completed" for x in ri.sign_request_id.request_item_ids)
                else "sent",
                "token": ri.access_token,
                "latitude": ri.latitude,
                "longitude": ri.longitude,
                "ip": _client_ip(self.env),
            }
        )
        ri.sign_request_id._sign()
        return True

    def sign(self, signature_values, frame_values=None):
        return self._sign(signature_values, frame_values=frame_values)

    def _refuse(self, refusal_reason="", name=None, email=None):
        self.ensure_one()
        ri = self.sudo()
        req = ri.sign_request_id
        if req.state == "shared":
            partner = self.env["res.partner"].sudo().search([("email", "=", email)], limit=1)
            if not partner:
                partner = (
                    self.env["res.partner"]
                    .sudo()
                    .create({"name": name or email or _("Public Signer"), "email": email or False})
                )
            dup = req.with_context(no_sign_mail=True).copy(
                {
                    "state": "sent",
                    "send_channel": "shared",
                    "request_item_ids": [
                        (0, 0, {"role_id": ri.role_id.id, "partner_id": partner.id})
                    ],
                }
            )
            dup._refuse(partner, refusal_reason=refusal_reason)
            return dup
        req._refuse(ri.partner_id, refusal_reason=refusal_reason)
        return req

    def delegate_signer(self, name, email):
        self.ensure_one()
        ri = self.sudo()
        if ri.state != "sent" or ri.sign_request_id.state != "sent":
            raise UserError(_("Completed or cancelled signers cannot be delegated."))
        if not ri.change_authorized:
            raise UserError(_("Delegation is not permitted for this signer role."))
        if not email or "@" not in email:
            raise ValidationError(_("Provide a valid email address for the delegate."))
        partner = self.env["res.partner"].sudo().search([("email", "=", email)], limit=1)
        if not partner:
            partner = self.env["res.partner"].sudo().create({"name": name or email, "email": email})
        old_name = ri.partner_id.name if ri.partner_id else _("Signer")
        ri.write(
            {
                "partner_id": partner.id,
                "signer_email": email,
                "access_token": str(uuid.uuid4()),
                "is_mail_sent": False,
            }
        )
        ri.sign_request_id.message_subscribe(partner_ids=[partner.id])
        self.env["sign.log"].sudo().create(
            {
                "sign_request_id": ri.sign_request_id.id,
                "sign_request_item_id": ri.id,
                "partner_id": partner.id,
                "user_id": self.env.uid,
                "action": "update",
                "request_state": ri.sign_request_id.state,
                "ip": _client_ip(self.env),
            }
        )
        ri.sign_request_id.message_post(
            body=_("Signing responsibility delegated from %s to %s (%s).")
            % (old_name, partner.name, email)
        )
        ri.send_signature_accesses()
        return ri


class SignRequestItemValue(models.Model):
    _name = "sign.request.item.value"
    _description = "Signature Request Field Value"

    sign_request_item_id = fields.Many2one(
        "sign.request.item",
        string="Signer Item",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sign_item_id = fields.Many2one(
        "sign.item",
        string="Template Field",
        required=True,
        index=True,
        ondelete="cascade",
    )
    sign_request_id = fields.Many2one(
        "sign.request",
        related="sign_request_item_id.sign_request_id",
        store=True,
        readonly=True,
    )
    value = fields.Text(string="Value")
    frame_value = fields.Text(string="Framed Image Value")
    frame_has_hash = fields.Boolean(string="Include Frame Hash", default=False)

    def write(self, vals):
        if not self.env.context.get("skip_constant_guard"):
            for rec in self:
                if rec.sign_item_id.constant and "value" in vals:
                    raise ValidationError(
                        _("Cannot modify read-only field '%s'.", rec.sign_item_id.name)
                    )
        return super().write(vals)


class SignRequestDocument(models.Model):
    _name = "sign.request.document"
    _description = "Signature Request Working Document"

    _unique_request_document = models.Constraint(
        "UNIQUE(sign_request_id, document_id)",
        "Each template document may appear only once per signature request.",
    )

    sign_request_id = fields.Many2one(
        "sign.request",
        string="Signature Request",
        required=True,
        index=True,
        ondelete="restrict",
    )
    document_id = fields.Many2one(
        "sign.document",
        string="Template Document",
        required=True,
        ondelete="restrict",
    )
    file = fields.Binary(string="PDF File", attachment=True, readonly=True)
    state = fields.Selection(
        [
            ("in_progress", "In Progress"),
            ("awaiting_signature", "Awaiting Signature"),
            ("completed", "Completed"),
        ],
        string="State",
        default="in_progress",
        required=True,
    )
    applied_item_ids = fields.Many2many(
        "sign.request.item",
        "sign_request_document_applied_items_rel",
        "request_document_id",
        "request_item_id",
        string="Applied Signers",
    )
    frozen_file = fields.Binary(string="Frozen PDF", attachment=True)

    def _collect_stamped_entries(self, request_items):
        self.ensure_one()
        entries = []
        for ri in request_items:
            for iv in ri.sign_item_value_ids:
                item = iv.sign_item_id
                if item.document_id != self.document_id or item.page < 1:
                    continue
                entries.append(
                    {
                        "page": item.page,
                        "posX": item.posX,
                        "posY": item.posY,
                        "width": item.width,
                        "height": item.height,
                        "alignment": item.alignment or "left",
                        "item_type": item.type_id.item_type,
                        "value": iv.value,
                        "frame_value": iv.frame_value,
                        "frame_has_hash": iv.frame_has_hash,
                        "frame_hash": ri.frame_hash,
                    }
                )
        return entries

    def _stamp_items_values(self, request_items):
        self.ensure_one()
        base_pdf = as_raw_bytes(self.document_id.attachment_id.raw)
        if not base_pdf:
            return b""
        entries = self._collect_stamped_entries(request_items)
        if not entries:
            return base_pdf
        overlay, regions = build_items_overlay_pdf(base_pdf, entries)
        return merge_overlay_incremental(base_pdf, overlay, regions, title="Sign Values")

    def _apply_completed_items(self):
        for rd in self.sudo():
            done_items = rd.sign_request_id.request_item_ids.filtered(
                lambda i: i.state == "completed"
            )
            stamped = rd._stamp_items_values(done_items)
            rd.write(
                {
                    "file": base64.b64encode(stamped).decode("ascii"),
                    "applied_item_ids": [(6, 0, done_items.ids)],
                }
            )

    def _finalize_documents(self):
        for rd in self.sudo():
            req = rd.sign_request_id
            done_items = req.request_item_ids.filtered(lambda i: i.state == "completed")
            pdf_bytes = rd._stamp_items_values(done_items)
            # Top-margin SHA-256 log hash overlay unless hidden
            if not req.certificate_reference:
                last_log = req.sign_log_ids.filtered(
                    lambda entry: entry.action in ("create", "sign") and entry.log_hash
                ).sorted(key=lambda entry: entry.id)[-1:]
                if last_log:
                    pdf_bytes = rd.document_id._render_log_hash_overlay(
                        pdf_bytes, last_log.log_hash
                    )
            # Cryptographic company sealing via Community PdfSigner if certificate configured
            company = req.communication_company_id or self.env.company
            pdf_bytes = apply_company_cryptographic_seal(pdf_bytes, company)
            rd.write(
                {
                    "file": base64.b64encode(pdf_bytes).decode("ascii"),
                    "frozen_file": base64.b64encode(pdf_bytes).decode("ascii"),
                    "state": "completed",
                    "applied_item_ids": [(6, 0, done_items.ids)],
                }
            )
