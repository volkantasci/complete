# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, ValidationError


class AccountBatchPayment(models.Model):
    _inherit = "account.batch.payment"

    is_sdd_batch = fields.Boolean(
        compute="_compute_is_sdd_batch",
    )
    sdd_required_collection_date = fields.Date(
        string="Required Collection Date",
        compute="_compute_sdd_required_collection_date",
        store=True,
        readonly=False,
        help="Target settlement date encoded in ISO 20022 ReqdColltnDt (min 2 calendar days).",
    )
    sdd_min_required_collection_date = fields.Date(
        compute="_compute_sdd_first_time_notice",
    )
    sdd_first_time_payment_ids = fields.Many2many(
        comodel_name="account.payment",
        compute="_compute_sdd_first_time_notice",
    )
    sdd_show_first_time_warning = fields.Boolean(
        compute="_compute_sdd_first_time_notice",
    )
    sdd_batch_booking = fields.Boolean(
        string="Batch Booking",
        default=False,
        help="Request the bank to post a single grouped entry on the bank statement (BtchBookg).",
    )
    sdd_scheme = fields.Selection(
        selection=[("CORE", "CORE"), ("B2B", "B2B")],
        string="SDD Scheme",
        compute="_compute_sdd_scheme",
        store=True,
        readonly=False,
        help="SEPA Direct Debit rulebook shared by every payment in this batch.",
    )

    @api.depends("batch_type", "payment_method_code")
    def _compute_is_sdd_batch(self):
        codes = set(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for batch in self:
            batch.is_sdd_batch = bool(
                batch.batch_type == "inbound" and batch.payment_method_code in codes
            )

    @api.depends("payment_ids.mandate_id.sdd_scheme", "is_sdd_batch")
    def _compute_sdd_scheme(self):
        for batch in self:
            if not batch.is_sdd_batch:
                batch.sdd_scheme = False
                continue
            schemes = [
                p.mandate_id.sdd_scheme
                for p in batch.payment_ids
                if p.mandate_id and p.mandate_id.sdd_scheme
            ]
            if schemes:
                batch.sdd_scheme = schemes[0]
            elif not batch.sdd_scheme:
                batch.sdd_scheme = "CORE"

    def _find_first_time_sdd_payments(self):
        self.ensure_one()
        first_time = self.env["account.payment"]
        for pay in self.payment_ids:
            mandate = pay.mandate_id
            if not mandate:
                continue
            prior_matched = mandate.payment_ids.filtered(
                lambda p, cid=pay.id: p.id != cid and p.is_matched
            )
            if not prior_matched:
                first_time |= pay
        return first_time

    @api.depends("is_sdd_batch", "payment_ids", "payment_ids.mandate_id.pre_notification_period")
    def _compute_sdd_required_collection_date(self):
        today = fields.Date.context_today(self)
        for batch in self:
            if not batch.is_sdd_batch:
                batch.sdd_required_collection_date = False
                continue
            first_time = batch._find_first_time_sdd_payments()
            base_offset = 5 if first_time else 2
            max_notice = max(
                (
                    p.mandate_id.pre_notification_period or 2
                    for p in batch.payment_ids
                    if p.mandate_id
                ),
                default=2,
            )
            suggested = today + timedelta(days=max(base_offset, max_notice))
            if not batch.sdd_required_collection_date:
                batch.sdd_required_collection_date = suggested

    @api.depends("is_sdd_batch", "payment_ids", "sdd_required_collection_date", "state")
    def _compute_sdd_first_time_notice(self):
        today = fields.Date.context_today(self)
        min_date = today + timedelta(days=2)
        five_days = today + timedelta(days=5)
        for batch in self:
            if not batch.is_sdd_batch:
                batch.sdd_min_required_collection_date = False
                batch.sdd_first_time_payment_ids = False
                batch.sdd_show_first_time_warning = False
                continue
            batch.sdd_min_required_collection_date = min_date
            first_time = batch._find_first_time_sdd_payments()
            batch.sdd_first_time_payment_ids = first_time
            batch.sdd_show_first_time_warning = bool(
                batch.state == "draft"
                and first_time
                and batch.sdd_required_collection_date
                and batch.sdd_required_collection_date < five_days
            )

    @api.constrains("batch_type", "payment_method_id", "sdd_scheme", "payment_ids")
    def _check_sdd_scheme_consistency(self):
        for batch in self:
            if not batch.is_sdd_batch:
                continue
            schemes = {
                p.mandate_id.sdd_scheme
                for p in batch.payment_ids
                if p.mandate_id and p.mandate_id.sdd_scheme
            }
            if len(schemes) > 1:
                raise ValidationError(
                    _(
                        "Cannot mix CORE and B2B SEPA Direct Debit mandates "
                        "in the same batch payment."
                    )
                )
            if batch.sdd_scheme and schemes and batch.sdd_scheme not in schemes:
                raise ValidationError(
                    _(
                        "All payments in this batch must match SDD Scheme %(scheme)s.",
                        scheme=batch.sdd_scheme,
                    )
                )

    @api.constrains("batch_type", "payment_method_id", "sdd_required_collection_date")
    def _check_sdd_collection_date(self):
        today = fields.Date.context_today(self)
        earliest = today + timedelta(days=2)
        for batch in self:
            if (
                batch.is_sdd_batch
                and batch.state == "draft"
                and batch.sdd_required_collection_date
                and batch.sdd_required_collection_date < earliest
            ):
                raise ValidationError(
                    _(
                        "Required Collection Date must be on or after %(earliest)s "
                        "(at least 2 days from today).",
                        earliest=earliest,
                    )
                )

    @api.model
    def _get_methods_generating_files(self):
        methods = super()._get_methods_generating_files()
        sdd_codes = self.env["account.payment.method"]._get_sdd_payment_method_code()
        return list(dict.fromkeys([*methods, *sdd_codes]))

    def _check_batch_validity(self):
        super()._check_batch_validity()
        if not self.is_sdd_batch:
            return
        if not (self.company_id.sdd_creditor_identifier or "").strip():
            settings_action = self.env.ref("account.action_account_config").id
            raise RedirectWarning(
                _(
                    "Configure a SEPA Creditor Identifier for %(company)s in Accounting Settings "
                    "before validating a SEPA Direct Debit batch.",
                    company=self.company_id.display_name,
                ),
                settings_action,
                _("Go to Settings"),
            )
        if (
            not self.journal_id.bank_account_id
            or self.journal_id.bank_account_id.account_type != "iban"
        ):
            raise ValidationError(
                _(
                    "Bank journal '%(journal)s' must have a valid IBAN account "
                    "for SEPA Direct Debit.",
                    journal=self.journal_id.display_name,
                )
            )
        today = fields.Date.context_today(self)
        earliest = today + timedelta(days=2)
        if not self.sdd_required_collection_date:
            self.sdd_required_collection_date = today + timedelta(
                days=5 if self._find_first_time_sdd_payments() else 2
            )
        elif self.sdd_required_collection_date < earliest:
            raise ValidationError(
                _(
                    "Required Collection Date must be on or after %(earliest)s "
                    "(at least 2 days from today).",
                    earliest=earliest,
                )
            )

    def check_payments_for_errors(self):
        errors = super().check_payments_for_errors()
        if not self.is_sdd_batch:
            return errors
        no_mandate = self.payment_ids.filtered(lambda p: not p.mandate_id)
        if no_mandate:
            errors.append(
                {
                    "title": _("Payments missing a linked SEPA Direct Debit mandate."),
                    "records": no_mandate,
                }
            )
        revoked = self.payment_ids.filtered(
            lambda p: p.mandate_id and p.mandate_id.state == "revoked"
        )
        if revoked:
            errors.append(
                {
                    "title": _(
                        "Revoked SEPA mandates cannot be included in an XML collection export."
                    ),
                    "records": revoked,
                    "help": _("Remove payments referencing revoked mandates before validating."),
                }
            )
        invalid_state = self.payment_ids.filtered(
            lambda p: (
                p.mandate_id
                and (
                    p.mandate_id.state in ("draft", "cancelled")
                    or (
                        p.mandate_id.state == "closed"
                        and not p.mandate_id.one_off
                        and p.mandate_id.end_date
                        and p.date
                        and p.mandate_id.end_date < p.date
                    )
                )
            )
        )
        if invalid_state:
            errors.append(
                {
                    "title": _(
                        "Payments referencing unvalidated, cancelled, or expired SEPA mandates."
                    ),
                    "records": invalid_state,
                }
            )
        non_eur = self.payment_ids.filtered(lambda p: p.currency_id.name != "EUR")
        if non_eur:
            errors.append(
                {
                    "title": _("SEPA Direct Debit XML export supports EUR payments only."),
                    "records": non_eur,
                }
            )
        schemes = {p.mandate_id.sdd_scheme for p in self.payment_ids if p.mandate_id}
        if len(schemes) > 1:
            errors.append(
                {
                    "title": _("Mixed CORE and B2B SEPA schemes detected in the same batch."),
                    "records": self.payment_ids,
                }
            )
        return errors

    def _generate_export_file(self):
        if not self.is_sdd_batch:
            return super()._generate_export_file()
        now_dt = datetime.utcnow()
        collection_date = self.sdd_required_collection_date or (
            fields.Date.context_today(self) + timedelta(days=2)
        )
        xml_bytes = self.payment_ids.generate_xml(
            company_id=self.company_id,
            required_collection_date=collection_date,
            batch_booking=self.sdd_batch_booking,
            version=self.journal_id.debit_sepa_pain_version,
        )
        filename = f"PAIN008{now_dt.strftime('%Y%m%d%H%M%S')}.xml"
        return {
            "file": self._encode_bytes(xml_bytes),
            "filename": filename,
            "mimetype": "application/xml",
        }

    def _send_sdd_pre_notifications(self):
        self.ensure_one()
        param_rec = (
            self.env["ir.config_parameter"]
            .sudo()
            .search(
                [("key", "=", "account_sepa_direct_debit.disable_sdd_pre_notification")], limit=1
            )
        )
        disabled = param_rec.value if param_rec else ""
        if str(disabled).strip().lower() in ("1", "true", "yes"):
            return
        template = self.env.ref(
            "account_sepa_direct_debit.mail_template_sdd_pre_notification",
            raise_if_not_found=False,
        )
        if not template:
            return
        for pay in self.payment_ids:
            if not pay.mandate_id:
                continue
            pay.with_context(
                sdd_collection_date=self.sdd_required_collection_date
            ).message_post_with_source(
                template,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )

    def _send_after_validation(self):
        super()._send_after_validation()
        if self.is_sdd_batch:
            self._send_sdd_pre_notifications()
