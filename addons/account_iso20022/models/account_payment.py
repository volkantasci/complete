# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .account_payment_method import ISO20022_CODES

SEPA_AREA_CURRENCIES = {
    "EUR", "GBP", "CHF", "SEK", "NOK", "DKK", "PLN", "CZK",
    "HUF", "RON", "BGN", "HRK", "ISK", "GIP", "XPF",
}


class CompleteIso20022Payment(models.Model):
    _inherit = "account.payment"

    sepa_pain_version = fields.Selection(
        related="payment_method_line_id.sepa_pain_version",
        string="SEPA pain.001 Version",
    )
    iso20022_priority = fields.Selection(
        selection=[
            ("NORM", "NORM - Normal"),
            ("HIGH", "HIGH - High"),
            ("URGP", "URGP - Critical urgency"),
            ("SVDA", "SVDA - Same day"),
        ],
        compute="_compute_iso20022_priority",
        store=True,
        readonly=False,
        string="ISO20022 Priority",
    )
    iso20022_charge_bearer = fields.Selection(
        selection=[
            ("SLEV", "Following service level"),
            ("SHAR", "Shared"),
            ("DEBT", "Borrower"),
            ("CRED", "Lender"),
        ],
        compute="_compute_iso20022_charge_bearer",
        store=True,
        readonly=False,
        tracking=True,
        string="ISO20022 Charge Bearer",
    )
    iso20022_uetr = fields.Char(
        string="UETR",
        copy=False,
        compute="_compute_iso20022_uetr",
        store=True,
        readonly=False,
        help="Unique End to End Transaction Reference. Automatically "
             "generated for generic ISO20022 payments.",
    )
    available_iso20022_priority = fields.Json(
        compute="_compute_available_iso20022_priority",
    )
    payment_method_is_iso20022 = fields.Boolean(
        related="payment_method_id.is_iso20022",
    )

    # ------------------------------------------------------------------
    # Bank account hooks
    # ------------------------------------------------------------------
    @api.model
    def _get_method_codes_using_bank_account(self) -> list:
        codes = super()._get_method_codes_using_bank_account()
        return codes + list(ISO20022_CODES)

    @api.model
    def _get_method_codes_needing_bank_account(self) -> list:
        codes = super()._get_method_codes_needing_bank_account()
        return codes + list(ISO20022_CODES)

    @api.constrains("payment_method_line_id", "journal_id")
    def _check_sepa_bank_account(self) -> None:
        for payment in self:
            if payment.payment_method_code != "sepa_ct":
                continue
            # Only outbound (debtor) journals need the SEPA bank check.
            journal = payment.journal_id
            bank_account = journal.bank_account_id
            if bank_account and bank_account.account_type != "iban":
                raise UserError(_(
                    "The bank account of the journal '%(journal)s' must "
                    "be an IBAN to use the SEPA Credit Transfer method.",
                    journal=journal.display_name,
                ))

    @api.constrains("payment_method_line_id", "currency_id")
    def _check_sepa_currency(self) -> None:
        for payment in self:
            if payment.payment_method_code == "sepa_ct":
                if payment.currency_id and payment.currency_id.name != "EUR":
                    raise UserError(_(
                        "SEPA Credit Transfers can only be executed in EUR."
                    ))

    @api.model
    def _get_payment_method_codes_to_exclude(self) -> list:
        excluded = super()._get_payment_method_codes_to_exclude()
        # Hide sepa_ct when the company currency is not a SEPA-area
        # currency: only sepa_ct is EUR restricted.
        if self.env.context.get("company_currency"):
            pass
        company = self.env.company
        currency = company.currency_id
        currency_name = currency.name if currency else False
        if currency_name and currency_name not in SEPA_AREA_CURRENCIES:
            excluded = excluded + ["sepa_ct"]
        return excluded

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        for vals in vals_list:
            if self.env.context.get("import_file"):
                continue
            if not vals.get("iso20022_uetr"):
                vals["iso20022_uetr"] = str(uuid.uuid4())
        return super().create(vals_list)

    @api.depends("payment_method_line_id.code")
    def _compute_iso20022_uetr(self) -> None:
        for payment in self:
            if payment.iso20022_uetr:
                continue
            code = payment.payment_method_line_id.code
            if code == "iso20022":
                payment.iso20022_uetr = str(uuid.uuid4())
            else:
                payment.iso20022_uetr = False

    @api.depends("payment_method_line_id.code", "journal_id")
    def _compute_iso20022_priority(self) -> None:
        for payment in self:
            code = payment.payment_method_line_id.code
            journal = payment.journal_id
            default = journal.iso20022_default_priority or "NORM"
            if code == "sepa_ct":
                if default in ("URGP", "SVDA"):
                    default = "HIGH"
                if default not in ("NORM", "HIGH"):
                    default = "NORM"
            payment.iso20022_priority = (
                payment.iso20022_priority if payment.iso20022_priority else default
            )

    @api.depends("payment_method_line_id.code")
    def _compute_available_iso20022_priority(self) -> None:
        for payment in self:
            if payment.payment_method_line_id.code == "sepa_ct":
                payment.available_iso20022_priority = ["NORM", "HIGH"]
            else:
                payment.available_iso20022_priority = [
                    "NORM", "HIGH", "URGP", "SVDA",
                ]

    @api.depends("payment_method_line_id.code", "journal_id")
    def _compute_iso20022_charge_bearer(self) -> None:
        for payment in self:
            if payment.iso20022_charge_bearer:
                continue
            code = payment.payment_method_line_id.code
            if code == "sepa_ct":
                payment.iso20022_charge_bearer = "SLEV"
            else:
                payment.iso20022_charge_bearer = \
                    payment.journal_id.iso20022_charge_bearer or "SHAR"

    # ------------------------------------------------------------------
    # Transaction UUID
    # ------------------------------------------------------------------
    def _compute_transaction_uuid(self):
        """Set a 32-char hex UUID4 transaction reference on iso20022
        payments.  Skipped when importing a payment file."""
        if self.env.context.get("import_file"):
            return super()._compute_transaction_uuid()
        for payment in self:
            code = payment.payment_method_line_id.code
            if code in ISO20022_CODES:
                if not payment.transaction_uuid or \
                        len(payment.transaction_uuid) != 32:
                    payment.transaction_uuid = uuid.uuid4().hex
            else:
                super(CompleteIso20022Payment, payment)._compute_transaction_uuid()