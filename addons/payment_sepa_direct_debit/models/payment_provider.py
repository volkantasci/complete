# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Online SEPA Direct Debit payment provider configuration, guards, and mandate/token builders."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.bank_account_number import (
    format_account_number,
    normalize_account_number,
    validate_iban,
)

_SDD_MODE = "sepa_direct_debit"
_SEPA_MANDATE_KIND = "sepa"


def _is_sdd_rec(rec):
    return rec.custom_mode == _SDD_MODE


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    custom_mode = fields.Selection(
        selection_add=[(_SDD_MODE, "SEPA Direct Debit")], ondelete={_SDD_MODE: "set null"}
    )

    def _get_code(self):
        self.ensure_one()
        return _SDD_MODE if (self.code == "custom" and _is_sdd_rec(self)) else super()._get_code()

    def _compute_feature_support_fields(self):
        super()._compute_feature_support_fields()
        for rec in self.filtered(_is_sdd_rec):
            rec.support_tokenization = True

    def _get_default_payment_method_codes(self):
        self.ensure_one()
        return {_SDD_MODE} if _is_sdd_rec(self) else super()._get_default_payment_method_codes()

    def _get_supported_currencies(self):
        self.ensure_one()
        return (
            self.env.ref("base.EUR") if _is_sdd_rec(self) else super()._get_supported_currencies()
        )

    def _is_tokenization_required(self, **kwargs) -> bool:
        if len(self) == 1 and _is_sdd_rec(self):
            return True
        return super()._is_tokenization_required(**kwargs)

    def _get_custom_bank_account(self):
        return (
            self.journal_id.bank_account_id
            if _is_sdd_rec(self)
            else super()._get_custom_bank_account()
        )

    def _get_journal_domain(self):
        base = super()._get_journal_domain()
        if not _is_sdd_rec(self):
            return base
        claimed = (
            self.env["account.payment.method.line"]
            .search(
                [
                    ("journal_id", "!=", False),
                    ("payment_provider_id", "!=", self._origin.id),
                    ("payment_provider_id.custom_mode", "=", _SDD_MODE),
                ]
            )
            .mapped("journal_id")
            .ids
        )
        return [*base, ("id", "not in", claimed)] if claimed else base

    @api.model
    def _find_available_providers(self, *args, **kwargs):
        found = super()._find_available_providers(*args, **kwargs)
        req_curr = kwargs.get("currency_id")
        if kwargs.get("is_validation"):
            found = found.filtered(lambda r: not _is_sdd_rec(r))
        elif req_curr:
            euro = self.env.ref("base.EUR", raise_if_not_found=False)
            if euro and req_curr != euro.id:
                found = found.filtered(lambda r: not _is_sdd_rec(r))
        return found

    @api.constrains("available_country_ids", "custom_mode")
    def _check_country_in_sepa_zone(self) -> None:
        zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        allowed = zone.country_ids if zone else self.env["res.country"]
        for rec in self.filtered(_is_sdd_rec):
            disallowed = rec.available_country_ids - allowed
            if disallowed:
                joined = ", ".join(disallowed.mapped("name"))
                raise ValidationError(
                    _(
                        "SEPA Direct Debit is restricted to SEPA-zone countries. "
                        "Remove non-SEPA entries: %(names)s.",
                        names=joined,
                    )
                )

    @api.constrains("company_id", "custom_mode", "is_live")
    def _check_has_creditor_identifier(self) -> None:
        for rec in self.filtered(lambda r: _is_sdd_rec(r) and r.is_live):
            if not (rec.company_id.sdd_creditor_identifier or "").strip():
                raise ValidationError(
                    _(
                        "Set a valid SEPA Creditor Identifier on company '%(company)s' in "
                        "Accounting Settings before turning SEPA Direct Debit Live.",
                        company=rec.company_id.display_name,
                    )
                )

    @api.constrains("custom_mode", "is_live")
    def _check_journal_iban_is_valid(self) -> None:
        for rec in self.filtered(lambda r: _is_sdd_rec(r) and r.is_live):
            acct = rec.journal_id.bank_account_id
            if not (rec.journal_id and acct and acct.account_type == "iban"):
                raise ValidationError(
                    _(
                        "Link a bank journal with a valid IBAN account before enabling Live mode "
                        "on the SEPA Direct Debit payment provider."
                    )
                )

    def write(self, vals):
        outcome = super().write(vals)
        if vals.keys() & {"journal_id", "is_live"}:
            self._check_journal_iban_is_valid()
        return outcome

    def _sdd_find_or_create_partner_bank(self, partner, iban, company):
        self.ensure_one()
        validate_iban(self.env, iban)
        compact = normalize_account_number(iban)
        holder = partner.commercial_partner_id
        bank_api = self.env["res.partner.bank"].sudo()
        match = bank_api.search(
            [("partner_id", "=", holder.id), ("sanitized_account_number", "=", compact)], limit=1
        )
        if match:
            return match
        pretty = format_account_number(self.env, compact)
        return bank_api.create(
            {
                "account_number": pretty,
                "partner_id": holder.id,
                "company_id": company.id,
                "allow_out_payment": False,
            }
        )

    def _sdd_find_or_create_mandate(self, partner, iban, company):
        self.ensure_one()
        holder = partner.commercial_partner_id
        acct = self._sdd_find_or_create_partner_bank(holder, iban, company)
        mandate_api = self.env["account.direct.debit.mandate"].sudo()
        crit = [
            ("company_id", "=", company.id),
            ("mandate_type", "=", _SEPA_MANDATE_KIND),
            ("partner_bank_id", "=", acct.id),
            ("partner_id", "=", holder.id),
            ("state", "in", ("active", "draft")),
        ]
        found = mandate_api.search(crit, order="state asc, id desc", limit=1)
        if found:
            return found
        return mandate_api.create(
            {
                "company_id": company.id,
                "mandate_type": "sepa",
                "partner_bank_id": acct.id,
                "partner_id": holder.id,
                "sdd_scheme": "CORE",
                "start_date": fields.Date.context_today(self),
                "state": "draft",
            }
        )

    def _resolve_sdd_online_method(self):
        self.ensure_one()
        inline = self.payment_method_ids.filtered(lambda m: m.code == _SDD_MODE)[:1]
        if inline:
            return inline
        return (
            self.env["payment.method"]
            .sudo()
            .search([("provider_id", "=", self.id), ("code", "=", _SDD_MODE)], limit=1)
        )

    def _sdd_create_token_for_mandate(self, mandate):
        self.ensure_one()
        tok_api = self.env["payment.token"].sudo()
        existing = tok_api.search(
            [
                ("active", "=", True),
                ("provider_id", "=", self.id),
                ("sdd_mandate_id", "=", mandate.id),
            ],
            limit=1,
        )
        if existing:
            return existing
        method_rec = self._resolve_sdd_online_method()
        details = (
            mandate.partner_bank_id.account_number if mandate.partner_bank_id else mandate.name
        )
        return tok_api.create(
            {
                "partner_id": mandate.commercial_partner_id.id,
                "payment_details": details,
                "payment_method_id": method_rec.id,
                "provider_id": self.id,
                "provider_ref": mandate.name,
                "sdd_mandate_id": mandate.id,
            }
        )
