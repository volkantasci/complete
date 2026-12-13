# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .account_payment_method import ISO20022_CODES
from .iso20022_text import normalize_iban

SEPA_MAX_AMOUNT = 999999999.99
ISO20022_CH_MAX_AMOUNT = 9999999999.99


class CompleteIso20022BatchPayment(models.Model):
    _inherit = "account.batch.payment"

    iso20022_batch_booking = fields.Boolean(
        default=False,
        string="Batch Booking",
        help="If the batch is booked, the individual payments will be "
             "booked as well when the file is processed by the bank.",
    )
    payment_method_is_iso20022 = fields.Boolean(
        related="payment_method_id.is_iso20022",
    )
    invalid_sct_partners_ids = fields.Many2many(
        comodel_name="res.partner",
        compute="_compute_invalid_sct_partners_ids",
        string="Invalid SCT Partners",
        help="Creditors whose commercial partner has no complete address "
             "(city and country) for a SEPA Credit Transfer.",
    )

    @api.depends("payment_ids", "payment_method_id.code")
    def _compute_invalid_sct_partners_ids(self):
        for batch in self:
            partners = self.env["res.partner"]
            if batch.payment_method_id.code == "sepa_ct":
                for payment in batch.payment_ids:
                    partner = payment.partner_id.commercial_partner_id
                    addresses = partner | partner.child_ids
                    has_valid_address = any(
                        address.city and address.country_id
                        for address in addresses
                    )
                    if not has_valid_address:
                        partners |= partner
            batch.invalid_sct_partners_ids = partners

    def action_invalid_partners_from_sct(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Invalid SEPA Partners"),
            "res_model": "res.partner",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", self.invalid_sct_partners_ids.ids)],
            "context": {},
        }

    @api.constrains("payment_ids")
    def _verify_batch_payment_lines(self):
        res = super()._verify_batch_payment_lines()
        for batch in self:
            payments = batch.payment_ids
            if not payments:
                continue
            pain_versions = payments.mapped("sepa_pain_version")
            pain_versions = [v for v in pain_versions if v]
            if len(set(pain_versions)) > 1:
                raise UserError(_(
                    "You cannot mix payments with different SEPA pain.001 "
                    "versions in the same batch."
                ))
            method_lines = payments.mapped("payment_method_line_id")
            if len(method_lines) > 1:
                raise UserError(_(
                    "You cannot mix payments using different payment "
                    "method lines in the same batch."
                ))
        return res

    @api.model
    def _get_methods_generating_files(self):
        methods = super()._get_methods_generating_files()
        return methods + list(ISO20022_CODES)

    def _validate_iso20022_batch(self) -> None:
        """Pre-validation: a rejected batch must stay in draft state."""
        Journal = self.env["account.journal"]
        for batch in self:
            code = batch.payment_method_id.code
            if code not in ISO20022_CODES:
                continue
            company = batch.company_id
            if code == "iso20022_se":
                if not company.iso20022_orgid_id:
                    raise UserError(_(
                        "The Organization Identification (OrgId) is required "
                        "on the company for Swedish ISO20022 credit "
                        "transfers."
                    ))
            if code == "sepa_ct":
                journal = batch.journal_id or Journal.browse()
                journal_bank = journal.bank_account_id
                if not journal_bank:
                    raise UserError(_(
                        "A debtor bank account is required on the journal "
                        "'%(journal)s' to send SEPA Credit Transfers.",
                        journal=journal.display_name or _("journal"),
                    ))
                if journal_bank.account_type != "iban" or \
                        len(normalize_iban(journal_bank.account_number)) < 15:
                    raise UserError(_(
                        "The debtor bank account of the journal "
                        "'%(journal)s' must be a valid IBAN to send SEPA "
                        "Credit Transfers.",
                        journal=journal.display_name or _("journal"),
                    ))
                if batch.currency_id and batch.currency_id.name != "EUR":
                    raise UserError(_(
                        "SEPA Credit Transfers can only be executed in EUR."
                    ))
            # Validate every BIC of the batch (journal and creditors).
            self._validate_batch_bic(batch.journal_id.bank_account_id)
            for payment in batch.payment_ids:
                if code == "sepa_ct":
                    if payment.currency_id != batch.currency_id:
                        raise UserError(_(
                            "The currency of the payment '%(payment)s' does "
                            "not match the batch currency.",
                            payment=payment.name,
                        ))
                    creditor_bank = payment.partner_bank_id
                    if not creditor_bank:
                        raise UserError(_(
                            "A recipient bank account is required on the "
                            "payment '%(payment)s'.",
                            payment=payment.name,
                        ))
                    if creditor_bank.account_type != "iban" or \
                            len(normalize_iban(
                                creditor_bank.account_number
                            )) < 15:
                        raise UserError(_(
                            "A valid creditor IBAN is required on the "
                            "payment '%(payment)s'.",
                            payment=payment.name,
                        ))
                self._validate_batch_bic(payment.partner_bank_id)

    @api.model
    def _validate_batch_bic(self, bank_account) -> None:
        """Validate an optional BIC through the journal BIC validator."""
        if not bank_account or not (bank_account.bank_bic or "").strip():
            return
        self.env["account.journal"]._get_cleaned_bic_code(
            bank_account.bank_bic
        )

    def validate_batch(self, initiate_payment: bool = False):
        # Run every check BEFORE super() so a rejected batch stays in draft
        # state and no XML file is generated.
        self._validate_iso20022_batch()
        return super().validate_batch(initiate_payment=initiate_payment)

    def check_payments_for_errors(self) -> list[dict]:
        findings = super().check_payments_for_errors()
        for batch in self:
            code = batch.payment_method_id.code
            if code not in ISO20022_CODES:
                continue
            missing_bank = batch.payment_ids.filtered(
                lambda payment: not payment.partner_bank_id
            )
            if missing_bank:
                findings.append({
                    "title": _(
                        "Some payments have no recipient bank account "
                        "configured."
                    ),
                    "records": missing_bank,
                    "help": _(
                        "Set a valid bank account on each payment before "
                        "validating the batch."
                    ),
                })
            max_amount = SEPA_MAX_AMOUNT
            if code == "iso20022_ch":
                max_amount = ISO20022_CH_MAX_AMOUNT
            over_cap = batch.payment_ids.filtered(
                lambda payment, cap=max_amount: (
                    payment.amount and payment.amount > cap
                )
            )
            if over_cap:
                findings.append({
                    "title": _(
                        "Some payments exceed the maximum allowed amount "
                        "%(amount)s for the method %(code)s.",
                        amount=max_amount,
                        code=code,
                    ),
                    "records": over_cap,
                    "help": _(
                        "Reduce the amount of the listed payments or split "
                        "them into another batch.",
                    ),
                })
        return findings

    def _get_export_file_name_prefix(self):
        self.ensure_one()
        if self.payment_method_id.code == "sepa_ct":
            return "SCT-"
        return "PAIN-"

    def _generate_export_file(self):
        self.ensure_one()
        code = self.payment_method_id.code
        journal = self.payment_ids.journal_id[:1]
        if not journal:
            raise UserError(_("The batch has no payments to export."))
        xml_bytes = journal.create_iso20022_credit_transfer(
            self.payment_ids, code,
            batch_booking=self.iso20022_batch_booking,
        )
        prefix = self._get_export_file_name_prefix()
        jrn_code = (self.journal_id.code or self.name or "batch").replace("/", "_")
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = f"{prefix}{jrn_code}-{timestamp}.xml"
        return {
            "file": base64.b64encode(xml_bytes),
            "filename": filename,
        }