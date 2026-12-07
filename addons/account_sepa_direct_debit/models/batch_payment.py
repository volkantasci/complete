# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""SEPA Direct Debit batch scheduling, scheme consistency, XML export, and pre-notification."""

from datetime import datetime, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, ValidationError

_SDD_BATCH_SCHEMES = [("CORE", "CORE"), ("B2B", "B2B")]
_MIN_COLLECTION_LEAD_DAYS = 2
_FIRST_COLLECTION_LEAD_DAYS = 5
_DISABLE_PRENOTIF_KEY = "account_sepa_direct_debit.disable_sdd_pre_notification"
_TRUTHY_FLAGS = frozenset({"1", "true", "yes"})


def _is_mandate_stale_for_payment(pay):
    auth = pay.mandate_id
    if not auth:
        return False
    if auth.state in ("draft", "cancelled"):
        return True
    return bool(
        auth.state == "closed"
        and not auth.one_off
        and auth.end_date
        and pay.date
        and auth.end_date < pay.date
    )


class AccountBatchPayment(models.Model):
    _inherit = "account.batch.payment"

    is_sdd_batch = fields.Boolean(compute="_compute_is_sdd_batch", string="Is SDD Batch")
    sdd_required_collection_date = fields.Date(
        "Required Collection Date",
        compute="_compute_sdd_required_collection_date",
        store=True,
        readonly=False,
        help="Settlement date encoded in ISO 20022 ReqdColltnDt (minimum 2 calendar days ahead).",
    )
    sdd_min_required_collection_date = fields.Date(
        compute="_compute_sdd_first_time_notice", string="Earliest Collection Date"
    )
    sdd_first_time_payment_ids = fields.Many2many(
        "account.payment", compute="_compute_sdd_first_time_notice", string="First-Time Collections"
    )
    sdd_show_first_time_warning = fields.Boolean(
        compute="_compute_sdd_first_time_notice", string="Show First-Time Notice"
    )
    sdd_batch_booking = fields.Boolean(
        "Batch Booking",
        default=False,
        help="Instruct the bank to post one grouped line on the statement (BtchBookg).",
    )
    sdd_scheme = fields.Selection(
        _SDD_BATCH_SCHEMES,
        "SDD Scheme",
        compute="_compute_sdd_scheme",
        store=True,
        readonly=False,
        help="SEPA Direct Debit rulebook shared across all items inside this batch.",
    )

    @api.depends("batch_type", "payment_method_code")
    def _compute_is_sdd_batch(self):
        sdd_set = frozenset(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for rec in self:
            rec.is_sdd_batch = rec.batch_type == "inbound" and rec.payment_method_code in sdd_set

    @api.depends("is_sdd_batch", "payment_ids.mandate_id.sdd_scheme")
    def _compute_sdd_scheme(self):
        for rec in self:
            if not rec.is_sdd_batch:
                rec.sdd_scheme = False
                continue
            found = [
                item.mandate_id.sdd_scheme for item in rec.payment_ids if item.mandate_id.sdd_scheme
            ]
            if found:
                rec.sdd_scheme = found[0]
            elif not rec.sdd_scheme:
                rec.sdd_scheme = "CORE"

    def _find_first_time_sdd_payments(self):
        self.ensure_one()
        unsettled = self.env["account.payment"]
        for item in self.payment_ids:
            auth = item.mandate_id
            if auth and not any(
                other.id != item.id and other.is_matched for other in auth.payment_ids
            ):
                unsettled |= item
        return unsettled

    @api.depends("is_sdd_batch", "payment_ids.mandate_id.pre_notification_period", "payment_ids")
    def _compute_sdd_required_collection_date(self):
        base_day = fields.Date.context_today(self)
        for rec in self:
            if not rec.is_sdd_batch:
                rec.sdd_required_collection_date = False
                continue
            if rec.sdd_required_collection_date:
                continue
            lead = (
                _FIRST_COLLECTION_LEAD_DAYS
                if rec._find_first_time_sdd_payments()
                else _MIN_COLLECTION_LEAD_DAYS
            )
            mandate_lead = max(
                (
                    item.mandate_id.pre_notification_period or _MIN_COLLECTION_LEAD_DAYS
                    for item in rec.payment_ids
                    if item.mandate_id
                ),
                default=_MIN_COLLECTION_LEAD_DAYS,
            )
            rec.sdd_required_collection_date = base_day + timedelta(days=max(lead, mandate_lead))

    @api.depends("is_sdd_batch", "payment_ids", "sdd_required_collection_date", "state")
    def _compute_sdd_first_time_notice(self):
        base_day = fields.Date.context_today(self)
        floor_day = base_day + timedelta(days=_MIN_COLLECTION_LEAD_DAYS)
        warn_day = base_day + timedelta(days=_FIRST_COLLECTION_LEAD_DAYS)
        for rec in self:
            if not rec.is_sdd_batch:
                rec.update(
                    {
                        "sdd_min_required_collection_date": False,
                        "sdd_first_time_payment_ids": False,
                        "sdd_show_first_time_warning": False,
                    }
                )
                continue
            first_items = rec._find_first_time_sdd_payments()
            rec.sdd_min_required_collection_date = floor_day
            rec.sdd_first_time_payment_ids = first_items
            rec.sdd_show_first_time_warning = bool(
                rec.state == "draft"
                and first_items
                and rec.sdd_required_collection_date
                and rec.sdd_required_collection_date < warn_day
            )

    @api.constrains("batch_type", "payment_ids", "payment_method_id", "sdd_scheme")
    def _check_sdd_scheme_consistency(self):
        for rec in self.filtered("is_sdd_batch"):
            distinct = {
                item.mandate_id.sdd_scheme for item in rec.payment_ids if item.mandate_id.sdd_scheme
            }
            if len(distinct) > 1:
                raise ValidationError(
                    _(
                        "Cannot mix CORE and B2B SEPA Direct Debit mandates "
                        "in the same batch payment."
                    )
                )
            if rec.sdd_scheme and distinct and rec.sdd_scheme not in distinct:
                raise ValidationError(
                    _(
                        "All payments in this batch must match SDD Scheme %(scheme)s.",
                        scheme=rec.sdd_scheme,
                    )
                )

    @api.constrains("batch_type", "payment_method_id", "sdd_required_collection_date")
    def _check_sdd_collection_date(self):
        floor_day = fields.Date.context_today(self) + timedelta(days=_MIN_COLLECTION_LEAD_DAYS)
        for rec in self.filtered(lambda b: b.is_sdd_batch and b.state == "draft"):
            if rec.sdd_required_collection_date and rec.sdd_required_collection_date < floor_day:
                raise ValidationError(
                    _(
                        "Required Collection Date must be on or after %(earliest)s "
                        "(at least 2 days from today).",
                        earliest=floor_day,
                    )
                )

    @api.model
    def _get_methods_generating_files(self):
        existing = super()._get_methods_generating_files()
        extra = self.env["account.payment.method"]._get_sdd_payment_method_code()
        return list(dict.fromkeys([*existing, *extra]))

    def _check_batch_validity(self):
        super()._check_batch_validity()
        if not self.is_sdd_batch:
            return
        if not (self.company_id.sdd_creditor_identifier or "").strip():
            cfg_id = self.env.ref("account.action_account_config").id
            msg = _(
                "Configure a SEPA Creditor Identifier for %(company)s in Accounting Settings "
                "before validating a SEPA Direct Debit batch.",
                company=self.company_id.display_name,
            )
            raise RedirectWarning(msg, cfg_id, _("Go to Settings"))
        acct = self.journal_id.bank_account_id
        if not acct or acct.account_type != "iban":
            raise ValidationError(
                _(
                    "Bank journal '%(journal)s' must have a valid IBAN account "
                    "for SEPA Direct Debit.",
                    journal=self.journal_id.display_name,
                )
            )
        base_day = fields.Date.context_today(self)
        floor_day = base_day + timedelta(days=_MIN_COLLECTION_LEAD_DAYS)
        if not self.sdd_required_collection_date:
            offset = (
                _FIRST_COLLECTION_LEAD_DAYS
                if self._find_first_time_sdd_payments()
                else _MIN_COLLECTION_LEAD_DAYS
            )
            self.sdd_required_collection_date = base_day + timedelta(days=offset)
        elif self.sdd_required_collection_date < floor_day:
            raise ValidationError(
                _(
                    "Required Collection Date must be on or after %(earliest)s "
                    "(at least 2 days from today).",
                    earliest=floor_day,
                )
            )

    def check_payments_for_errors(self):
        findings = super().check_payments_for_errors()
        if not self.is_sdd_batch:
            return findings
        rules = [
            (
                self.payment_ids.filtered(lambda p: not p.mandate_id),
                _("Payments missing a linked SEPA Direct Debit mandate."),
                None,
            ),
            (
                self.payment_ids.filtered(lambda p: p.mandate_id.state == "revoked"),
                _("Revoked SEPA mandates cannot be included in an XML collection export."),
                _("Remove payments referencing revoked mandates before validating."),
            ),
            (
                self.payment_ids.filtered(_is_mandate_stale_for_payment),
                _("Payments referencing unvalidated, cancelled, or expired SEPA mandates."),
                None,
            ),
            (
                self.payment_ids.filtered(lambda p: p.currency_id.name != "EUR"),
                _("SEPA Direct Debit XML export supports EUR payments only."),
                None,
            ),
        ]
        for subset, headline, guidance in rules:
            if subset:
                entry = {"title": headline, "records": subset}
                if guidance:
                    entry["help"] = guidance
                findings.append(entry)
        if len({item.mandate_id.sdd_scheme for item in self.payment_ids if item.mandate_id}) > 1:
            findings.append(
                {
                    "title": _("Mixed CORE and B2B SEPA schemes detected in the same batch."),
                    "records": self.payment_ids,
                }
            )
        return findings

    def _generate_export_file(self):
        if not self.is_sdd_batch:
            return super()._generate_export_file()
        stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        target_day = self.sdd_required_collection_date or (
            fields.Date.context_today(self) + timedelta(days=_MIN_COLLECTION_LEAD_DAYS)
        )
        payload_bytes = self.payment_ids.generate_xml(
            company_id=self.company_id,
            required_collection_date=target_day,
            batch_booking=self.sdd_batch_booking,
            version=self.journal_id.debit_sepa_pain_version,
        )
        return {
            "file": self._encode_bytes(payload_bytes),
            "filename": f"PAIN008{stamp}.xml",
            "mimetype": "application/xml",
        }

    def _is_pre_notification_disabled(self):
        row = (
            self.env["ir.config_parameter"]
            .sudo()
            .search([("key", "=", _DISABLE_PRENOTIF_KEY)], limit=1)
        )
        return bool(row and str(row.value or "").strip().lower() in _TRUTHY_FLAGS)

    def _send_sdd_pre_notifications(self):
        self.ensure_one()
        if self._is_pre_notification_disabled():
            return
        tpl = self.env.ref(
            "account_sepa_direct_debit.mail_template_sdd_pre_notification", raise_if_not_found=False
        )
        if not tpl:
            return
        for item in self.payment_ids.filtered("mandate_id"):
            item.with_context(
                sdd_collection_date=self.sdd_required_collection_date
            ).message_post_with_source(tpl, message_type="comment", subtype_xmlid="mail.mt_comment")

    def _send_after_validation(self):
        super()._send_after_validation()
        if self.is_sdd_batch:
            self._send_sdd_pre_notifications()
