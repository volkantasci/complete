# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Core customer direct debit authorization lifecycle, validation, and expiry cron."""

import uuid
from datetime import timedelta

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError

_MANDATE_STATES = [
    ("draft", "Draft"),
    ("active", "Active"),
    ("cancelled", "Cancelled"),
    ("revoked", "Revoked"),
    ("closed", "Closed"),
]
_BASE_MANDATE_TYPES = [("generic", "Direct Debit")]
_SETTLED_PAY_STATES = frozenset({"paid", "reconciled"})
_RECEIVABLE_MOVE_TYPES = frozenset({"out_invoice", "in_refund"})
_EXPIRY_NOTICE_HORIZON_DAYS = 30


def _default_mandate_reference(_rec=None):
    ts = fields.Datetime.now().strftime("%Y%m%d%H%M%S")
    token = uuid.uuid4().hex[:6].upper()
    return f"DDM-{ts}-{token}"


def _open_record_form(model_name, record_id):
    return {
        "type": "ir.actions.act_window",
        "res_model": model_name,
        "res_id": record_id,
        "view_mode": "form",
        "views": [[False, "form"]],
    }


def _open_filtered_list(title, model_name, record_ids):
    return {
        "name": title,
        "type": "ir.actions.act_window",
        "res_model": model_name,
        "view_mode": "list,form",
        "domain": [("id", "in", record_ids)],
        "context": {"create": False},
    }


_RO_FLAG = {"default": False, "readonly": True, "copy": False}
_BANK_OWNER_DOMAIN = "[('partner_id', '=', partner_id)]"


class CustomerDirectDebitMandate(models.Model):
    _name = "account.direct.debit.mandate"
    _description = "Customer Direct Debit Mandate"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]
    _order = "start_date, id"

    _name_unique = models.Constraint(
        "UNIQUE(name)", "The direct debit mandate identifier must be globally unique."
    )

    name = fields.Char(
        "Identifier",
        required=True,
        copy=False,
        default=_default_mandate_reference,
        tracking=True,
        help="Unique authorization identifier issued for this customer mandate.",
    )
    mandate_type = fields.Selection(
        _BASE_MANDATE_TYPES,
        "Mandate Type",
        default="generic",
        compute="_compute_mandate_type",
        store=True,
        readonly=False,
        required=True,
        help="Direct debit framework governing this customer authorization.",
    )
    state = fields.Selection(
        _MANDATE_STATES,
        "State",
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    is_sent = fields.Boolean("Sent to customer", default=False, tracking=True, copy=False)
    one_off = fields.Boolean(
        "One-off Mandate",
        default=False,
        help="Close this authorization automatically right after its first confirmed pull.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        "Customer",
        required=True,
        index=True,
        check_company=True,
        tracking=True,
        help="Customer granting permission to initiate direct debit collections.",
    )
    commercial_partner_id = fields.Many2one(
        "res.partner",
        related="partner_id.commercial_partner_id",
        store=True,
        readonly=True,
        string="Commercial Entity",
    )
    partner_bank_id = fields.Many2one(
        "res.partner.bank",
        "Bank Account",
        domain=_BANK_OWNER_DOMAIN,
        check_company=True,
        tracking=True,
        help="Trusted customer bank account used for direct debit collections.",
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        required=True,
        index=True,
        default=lambda s: s.env.company,
        help="Creditor company authorized to submit collections.",
    )
    start_date = fields.Date(
        "Start Date",
        required=True,
        default=lambda s: fields.Date.context_today(s),
        tracking=True,
        help="Effective date starting when collections are permitted.",
    )
    end_date = fields.Date(
        "End Date",
        tracking=True,
        help="Optional cutoff date after which this mandate transitions to closed.",
    )
    pre_notification_period = fields.Integer(
        "Pre-notification",
        compute="_compute_pre_notification_period",
        store=True,
        readonly=False,
        default=2,
        help="Minimum advance warning in calendar days provided before debiting.",
    )
    expiration_warning_already_sent = fields.Boolean("Expiry Notice Sent", **_RO_FLAG)
    last_validity_check_time = fields.Datetime("Last Validity Check", readonly=True, copy=False)
    payment_ids = fields.One2many("account.payment", "mandate_id", "Payments", readonly=True)
    payments_to_collect_nber = fields.Integer("Collections", compute="_compute_mandate_counters")
    paid_invoice_ids = fields.Many2many(
        "account.move", compute="_compute_mandate_counters", string="Paid Invoices"
    )
    paid_invoices_nber = fields.Integer("Invoices Paid", compute="_compute_mandate_counters")
    mandate_pdf_file = fields.Binary("Mandate PDF", attachment=True, copy=False)
    alerts = fields.Json("Alerts", compute="_compute_alerts")

    @api.depends("company_id")
    def _compute_mandate_type(self) -> None:
        for rec in self:
            if not rec.mandate_type:
                rec.mandate_type = "generic"

    @api.depends("mandate_type")
    def _compute_pre_notification_period(self) -> None:
        for rec in self:
            floor_days = rec._get_min_pre_notification_days()
            if (rec.pre_notification_period or 0) < floor_days:
                rec.pre_notification_period = floor_days

    def _get_min_pre_notification_days(self):
        self.ensure_one()
        return 0

    @api.depends("payment_ids.reconciled_invoice_ids", "payment_ids.state")
    def _compute_mandate_counters(self):
        for rec in self:
            posted = rec.payment_ids.filtered(lambda p: p.state in _SETTLED_PAY_STATES)
            linked_docs = posted.mapped("reconciled_invoice_ids").filtered(
                lambda mv: mv.move_type in _RECEIVABLE_MOVE_TYPES
            )
            rec.payments_to_collect_nber = len(posted)
            rec.paid_invoice_ids = linked_docs
            rec.paid_invoices_nber = len(linked_docs)

    @api.depends("partner_id.commercial_partner_id", "partner_id")
    def _compute_alerts(self):
        for rec in self:
            parent_entity = rec.partner_id.commercial_partner_id if rec.partner_id else False
            if parent_entity and rec.partner_id != parent_entity:
                rec.alerts = {
                    "non_commercial_partner": {
                        "level": "warning",
                        "message": _(
                            "This contact belongs to parent organization %(parent)s. Confirm "
                            "whether the mandate should be registered directly on the "
                            "parent entity.",
                            parent=parent_entity.display_name,
                        ),
                        "action_text": _("Open parent contact"),
                        "action": _open_record_form("res.partner", parent_entity.id),
                    }
                }
            else:
                rec.alerts = False

    def _compute_display_name(self):
        fallback = _("New Mandate")
        for rec in self:
            rec.display_name = rec.partner_id.name or rec.name or fallback

    @api.onchange("partner_id")
    def _onchange_partner_id_pick_bank(self):
        for rec in self:
            if not rec.partner_id:
                rec.partner_bank_id = False
            elif rec.partner_bank_id.partner_id != rec.partner_id:
                rec.partner_bank_id = rec.partner_id.bank_ids[:1]

    @api.constrains("end_date", "start_date")
    def _check_dates(self):
        for rec in self:
            if rec.end_date and rec.start_date and rec.end_date < rec.start_date:
                raise ValidationError(_("Mandate end date cannot be earlier than the start date."))

    @api.constrains("partner_bank_id", "partner_id")
    def _check_bank_owner(self):
        for rec in self:
            if rec.partner_bank_id and rec.partner_bank_id.partner_id != rec.partner_id:
                raise ValidationError(
                    _(
                        "The selected bank account must belong to customer %(partner)s.",
                        partner=rec.partner_id.display_name,
                    )
                )

    @api.constrains("mandate_type", "pre_notification_period")
    def _check_pre_notification_period(self):
        for rec in self:
            floor_days = rec._get_min_pre_notification_days()
            if rec.pre_notification_period < floor_days:
                raise ValidationError(
                    _(
                        "Pre-notification notice must be at least %(days)s day(s) "
                        "for this mandate type.",
                        days=floor_days,
                    )
                )

    def unlink(self):
        if any(rec.state != "draft" for rec in self):
            raise UserError(
                _(
                    "Only draft direct debit mandates may be deleted. "
                    "Close or cancel active records instead."
                )
            )
        return super().unlink()

    def _check_customer_details_for_mandate(self):
        self.ensure_one()
        if not self.partner_id.country_id:
            cust_label = self.partner_id.display_name
            msg = _(
                "Customer %(partner)s requires a country before sending "
                "or validating this mandate.",
                partner=cust_label,
            )
            raise RedirectWarning(
                msg, _open_record_form("res.partner", self.partner_id.id), _("Open Customer")
            )

    def _check_before_validation(self):
        self.ensure_one()
        self._check_customer_details_for_mandate()
        if not self.partner_bank_id:
            raise UserError(_("Assign a customer bank account before activating this mandate."))
        if not self.partner_bank_id.with_company(self.company_id).allow_out_payment:
            msg = _(
                "Bank account %(acc)s must be marked as Trusted before activation. "
                "Review the account details (requires bank-validation rights).",
                acc=self.partner_bank_id.display_name,
            )
            raise RedirectWarning(
                msg,
                _open_record_form("res.partner.bank", self.partner_bank_id.id),
                _("Review Bank Account"),
            )

    def _get_default_send_template(self):
        self.ensure_one()
        return self.env.ref(
            "account_direct_debit.mail_template_mandate_send", raise_if_not_found=False
        )

    def action_send_and_print(self):
        self.ensure_one()
        self._check_customer_details_for_mandate()
        tpl = self._get_default_send_template()
        dlg = self.env["account.mandate.send.wizard"].create(
            {
                "mandate_id": self.id,
                "template_id": tpl.id if tpl else False,
                "recipient_ids": [(6, 0, self.partner_id.ids)],
            }
        )
        return {
            "name": _("Send"),
            "type": "ir.actions.act_window",
            "res_model": "account.mandate.send.wizard",
            "view_mode": "form",
            "res_id": dlg.id,
            "target": "new",
        }

    def action_validate_mandate(self) -> bool:
        if not self.env.su and not self.env.user.has_group("account.group_validate_bank_account"):
            raise AccessError(
                _(
                    "Validating a direct debit mandate requires the Validate Bank Accounts "
                    "permission."
                )
            )
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft mandates can be validated."))
            rec._check_before_validation()
            rec.state = "active"
        return True

    def _confirm(self):
        for rec in self.filtered(lambda r: r.state == "draft"):
            acct = (
                rec.partner_bank_id.with_company(rec.company_id) if rec.partner_bank_id else False
            )
            if acct and not acct.allow_out_payment:
                acct.sudo().write({"allow_out_payment": True})
            rec.state = "active"
        return True

    def action_cancel_mandate(self) -> bool:
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft mandates can be cancelled."))
            rec.state = "cancelled"
        return True

    def action_close_mandate(self) -> bool:
        now_day = fields.Date.context_today(self)
        for rec in self:
            if rec.state != "active":
                raise UserError(_("Only active mandates can be closed."))
            patch = {"state": "closed"}
            if not rec.end_date or rec.end_date > now_day:
                patch["end_date"] = now_day
            rec.write(patch)
        return True

    def action_revoke_mandate(self) -> bool:
        for rec in self:
            if rec.state != "active":
                raise UserError(_("Only active mandates can be revoked."))
            rec.state = "revoked"
        return True

    def action_view_paid_invoices(self) -> dict:
        self.ensure_one()
        return _open_filtered_list(_("Invoices Paid"), "account.move", self.paid_invoice_ids.ids)

    def action_view_payments_to_collect(self) -> dict:
        self.ensure_one()
        posted_ids = self.payment_ids.filtered(lambda p: p.state in _SETTLED_PAY_STATES).ids
        return _open_filtered_list(_("Collections"), "account.payment", posted_ids)

    @api.model
    def _get_usable_mandate_domain(self, company_id, partner_id, date, mandate_type=None):
        partner_rec = (
            self.env["res.partner"].browse(partner_id)
            if isinstance(partner_id, int)
            else partner_id
        )
        owner_id = company_id if isinstance(company_id, int) else company_id.id
        check_day = date or fields.Date.context_today(self)
        clauses = [
            ("company_id", "=", owner_id),
            ("commercial_partner_id", "=", partner_rec.commercial_partner_id.id),
            ("state", "=", "active"),
            ("start_date", "<=", check_day),
            "|",
            ("end_date", "=", False),
            ("end_date", ">=", check_day),
        ]
        if mandate_type:
            clauses.append(("mandate_type", "=", mandate_type))
        return clauses

    @api.model
    def _get_usable_mandate(self, company_id, partner_id, date, mandate_type=None):
        if not company_id or not partner_id:
            return self.browse()
        clauses = self._get_usable_mandate_domain(
            company_id, partner_id, date, mandate_type=mandate_type
        )
        return self.search(clauses, order="start_date desc, id desc", limit=1)

    def _get_expiry_date_per_mandate(self) -> dict:
        return {rec.id: rec.end_date for rec in self}

    def _update_and_partition_state_by_validity(self) -> tuple:
        now_day = fields.Date.context_today(self)
        checked_at = fields.Datetime.now()
        expiries = self._get_expiry_date_per_mandate()
        active_slice = self.filtered(lambda r: r.state == "active")
        lapsed = active_slice.filtered(
            lambda r: bool(expiries.get(r.id) and expiries[r.id] < now_day)
        )
        remaining = active_slice - lapsed
        if lapsed:
            lapsed.write({"state": "closed", "last_validity_check_time": checked_at})
        if remaining:
            remaining.write({"last_validity_check_time": checked_at})
        return remaining, lapsed

    def _get_expiry_reminder_template(self):
        self.ensure_one()
        return self.env.ref(
            "account_direct_debit.mail_template_mandate_expiry_warning", raise_if_not_found=False
        )

    def _post_expiry_note_once(self, expiry_date):
        self.ensure_one()
        snippet = Markup("<p>%s <strong>%s</strong> (%s: %s).</p>") % (
            _("Direct debit mandate scheduled to expire on"),
            expiry_date,
            _("Reference"),
            self.name,
        )
        self.message_post(
            body=snippet,
            subject=_("Direct Debit Mandate Expiration Notice: %s", self.name),
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )
        self.expiration_warning_already_sent = True

    @api.model
    def cron_update_and_remind_expired_mandates(self, batch_size: int = 1000) -> bool:
        now_day = fields.Date.context_today(self)
        horizon = now_day + timedelta(days=_EXPIRY_NOTICE_HORIZON_DAYS)
        cursor = 0
        while True:
            chunk = self.search(
                [("state", "=", "active")], order="id asc", offset=cursor, limit=batch_size
            )
            if not chunk:
                break
            expiries = chunk._get_expiry_date_per_mandate()
            remaining, _lapsed = chunk._update_and_partition_state_by_validity()
            for rec in remaining:
                exp = expiries.get(rec.id)
                in_window = bool(exp and now_day <= exp <= horizon)
                if in_window and not rec.expiration_warning_already_sent:
                    rec._post_expiry_note_once(exp)
                elif not in_window and rec.expiration_warning_already_sent:
                    rec.expiration_warning_already_sent = False
            cursor += len(remaining)
            if len(chunk) < batch_size:
                break
        return True
