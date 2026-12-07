# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.bank_account_number import (
    format_account_number,
    normalize_account_number,
    validate_iban,
)


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    custom_mode = fields.Selection(
        selection_add=[("sepa_direct_debit", "SEPA Direct Debit")],
        ondelete={"sepa_direct_debit": "set null"},
    )

    def _get_code(self):
        self.ensure_one()
        if self.code == "custom" and self.custom_mode == "sepa_direct_debit":
            return "sepa_direct_debit"
        return super()._get_code()

    def _compute_feature_support_fields(self):
        super()._compute_feature_support_fields()
        for provider in self.filtered(lambda p: p.custom_mode == "sepa_direct_debit"):
            provider.support_tokenization = True

    def _get_default_payment_method_codes(self):
        self.ensure_one()
        if self.custom_mode == "sepa_direct_debit":
            return {"sepa_direct_debit"}
        return super()._get_default_payment_method_codes()

    def _get_supported_currencies(self):
        self.ensure_one()
        if self.custom_mode == "sepa_direct_debit":
            return self.env.ref("base.EUR")
        return super()._get_supported_currencies()

    def _is_tokenization_required(self, **_kwargs):
        if len(self) == 1 and self.custom_mode == "sepa_direct_debit":
            return True
        return super()._is_tokenization_required(**_kwargs)

    def _get_custom_bank_account(self):
        if self.custom_mode == "sepa_direct_debit":
            return self.journal_id.bank_account_id
        return super()._get_custom_bank_account()

    def _get_journal_domain(self):
        domain = super()._get_journal_domain()
        if self.custom_mode == "sepa_direct_debit":
            used_lines = self.env["account.payment.method.line"].search(
                [
                    ("payment_provider_id.custom_mode", "=", "sepa_direct_debit"),
                    ("payment_provider_id", "!=", self._origin.id),
                    ("journal_id", "!=", False),
                ]
            )
            used_ids = used_lines.mapped("journal_id").ids
            if used_ids:
                domain = [*domain, ("id", "not in", used_ids)]
        return domain

    @api.model
    def _find_available_providers(
        self,
        company_id,
        partner_id,
        amount,
        *,
        currency_id=None,
        force_tokenization=False,
        is_express_checkout=False,
        is_validation=False,
        report=None,
        **kwargs,
    ):
        providers = super()._find_available_providers(
            company_id,
            partner_id,
            amount,
            currency_id=currency_id,
            force_tokenization=force_tokenization,
            is_express_checkout=is_express_checkout,
            is_validation=is_validation,
            report=report,
            **kwargs,
        )
        if is_validation:
            providers = providers.filtered(lambda p: p.custom_mode != "sepa_direct_debit")
        if currency_id:
            eur = self.env.ref("base.EUR", raise_if_not_found=False)
            if eur and currency_id != eur.id:
                providers = providers.filtered(lambda p: p.custom_mode != "sepa_direct_debit")
        return providers

    @api.constrains("available_country_ids", "custom_mode")
    def _check_country_in_sepa_zone(self):
        sepa_zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        sepa_countries = sepa_zone.country_ids if sepa_zone else self.env["res.country"]
        for provider in self.filtered(lambda p: p.custom_mode == "sepa_direct_debit"):
            outside = provider.available_country_ids - sepa_countries
            if outside:
                raise ValidationError(
                    _(
                        "SEPA Direct Debit is restricted to SEPA-zone countries. "
                        "Remove non-SEPA entries: %(names)s.",
                        names=", ".join(outside.mapped("name")),
                    )
                )

    @api.constrains("is_live", "custom_mode", "company_id")
    def _check_has_creditor_identifier(self):
        for provider in self.filtered(lambda p: p.custom_mode == "sepa_direct_debit" and p.is_live):
            if not (provider.company_id.sdd_creditor_identifier or "").strip():
                raise ValidationError(
                    _(
                        "Set a valid SEPA Creditor Identifier on company '%(company)s' "
                        "in Accounting Settings before turning SEPA Direct Debit Live.",
                        company=provider.company_id.display_name,
                    )
                )

    @api.constrains("is_live", "custom_mode")
    def _check_journal_iban_is_valid(self):
        for provider in self.filtered(lambda p: p.custom_mode == "sepa_direct_debit" and p.is_live):
            bank = provider.journal_id.bank_account_id
            if not provider.journal_id or not bank or bank.account_type != "iban":
                raise ValidationError(
                    _(
                        "Link a bank journal with a valid IBAN account before enabling Live mode "
                        "on the SEPA Direct Debit payment provider."
                    )
                )

    def write(self, vals):
        res = super().write(vals)
        if "journal_id" in vals or "is_live" in vals:
            self._check_journal_iban_is_valid()
        return res

    def _sdd_find_or_create_partner_bank(self, partner, iban, company):
        self.ensure_one()
        validate_iban(self.env, iban)
        clean_iban = normalize_account_number(iban)
        commercial = partner.commercial_partner_id
        bank_model = self.env["res.partner.bank"].sudo()
        existing = bank_model.search(
            [
                ("sanitized_account_number", "=", clean_iban),
                ("partner_id", "=", commercial.id),
            ],
            limit=1,
        )
        if existing:
            return existing
        return bank_model.create(
            {
                "account_number": format_account_number(self.env, clean_iban),
                "partner_id": commercial.id,
                "company_id": company.id,
                "allow_out_payment": False,
            }
        )

    def _sdd_find_or_create_mandate(self, partner, iban, company):
        self.ensure_one()
        commercial = partner.commercial_partner_id
        partner_bank = self._sdd_find_or_create_partner_bank(commercial, iban, company)
        mandate_model = self.env["account.direct.debit.mandate"].sudo()
        existing = mandate_model.search(
            [
                ("partner_id", "=", commercial.id),
                ("partner_bank_id", "=", partner_bank.id),
                ("company_id", "=", company.id),
                ("mandate_type", "=", "sepa"),
                ("state", "in", ("active", "draft")),
            ],
            order="state asc, id desc",
            limit=1,
        )
        if existing:
            return existing
        return mandate_model.create(
            {
                "partner_id": commercial.id,
                "partner_bank_id": partner_bank.id,
                "company_id": company.id,
                "mandate_type": "sepa",
                "sdd_scheme": "CORE",
                "start_date": fields.Date.context_today(self),
                "state": "draft",
            }
        )

    def _sdd_create_token_for_mandate(self, mandate):
        self.ensure_one()
        token_model = self.env["payment.token"].sudo()
        existing = token_model.search(
            [
                ("provider_id", "=", self.id),
                ("sdd_mandate_id", "=", mandate.id),
                ("active", "=", True),
            ],
            limit=1,
        )
        if existing:
            return existing
        pm = self.payment_method_ids.filtered(lambda m: m.code == "sepa_direct_debit")[:1]
        if not pm:
            pm = (
                self.env["payment.method"]
                .sudo()
                .search(
                    [("code", "=", "sepa_direct_debit"), ("provider_id", "=", self.id)],
                    limit=1,
                )
            )
        iban_label = (
            mandate.partner_bank_id.account_number if mandate.partner_bank_id else mandate.name
        )
        return token_model.create(
            {
                "provider_id": self.id,
                "payment_method_id": pm.id,
                "payment_details": iban_label,
                "partner_id": mandate.commercial_partner_id.id,
                "provider_ref": mandate.name,
                "sdd_mandate_id": mandate.id,
            }
        )
