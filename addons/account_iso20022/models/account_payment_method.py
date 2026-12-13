# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import consteq

from .iso20022_text import normalize_iban

ISO20022_CODES = (
    "sepa_ct",
    "iso20022",
    "iso20022_se",
    "iso20022_ch",
    "iso20022_us",
)


class CompleteIso20022PaymentMethod(models.Model):
    _inherit = "account.payment.method"

    is_iso20022 = fields.Boolean(
        compute="_compute_is_iso20022",
    )

    @api.depends("code")
    def _compute_is_iso20022(self) -> None:
        for method in self:
            method.is_iso20022 = (
                method.code == "sepa_ct" or method.code.startswith("iso20022")
            )

    @api.model
    def _get_currency_ids(self, code: str) -> list[int]:
        currencies = {
            "sepa_ct": "base.EUR",
            "iso20022_se": "base.SEK",
            "iso20022_ch": "base.CHF",
            "iso20022_us": "base.USD",
        }
        xmlid = currencies.get(code)
        if not xmlid:
            return []
        currency = self.env.ref(xmlid, raise_if_not_found=False)
        return currency.ids if currency else []

    @api.model
    def _get_payment_method_information(self) -> dict:
        res = super()._get_payment_method_information()
        for code in ISO20022_CODES:
            info = {"mode": "multi", "type": ("bank",)}
            currency_ids = self._get_currency_ids(code)
            if currency_ids:
                info["currency_ids"] = currency_ids
            res[code] = info
        return res

    @api.model
    def _get_payment_method_domain(self, code, with_currency=True, with_country=True):
        domain = super()._get_payment_method_domain(code, with_currency, with_country)
        if code == "iso20022" and with_currency:
            eur = self.env.ref("base.EUR", raise_if_not_found=False)
            if eur:
                domain = Domain.AND([
                    domain,
                    [
                        "|",
                        "&", ("currency_id", "!=", False), ("currency_id", "!=", eur.id),
                        "&", ("currency_id", "=", False), ("company_id.currency_id", "!=", eur.id),
                    ],
                ])
        return domain


class CompleteIso20022PaymentMethodLine(models.Model):
    _inherit = "account.payment.method.line"

    bank_account_id = fields.Many2one(
        related="journal_id.bank_account_id",
        readonly=True,
    )

    is_sepa_ct_payment_method = fields.Boolean(
        compute="_compute_is_sepa_ct_payment_method",
    )

    sepa_pain_version = fields.Selection(
        selection=[
            ("pain.001.001.03.austrian.004", "pain.001.001.03 austrian.004"),
            ("pain.001.001.03.de", "pain.001.001.03 de"),
            ("pain.001.001.09", "pain.001.001.09"),
            ("pain.001.001.03", "pain.001.001.03"),
        ],
        compute="_compute_sepa_pain_version",
        store=True,
        readonly=False,
        string="XML Version",
        help="The version of the SEPA pain.001 xml document to generate.",
    )

    @api.depends("code")
    def _compute_is_sepa_ct_payment_method(self) -> None:
        force_sepa = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("iso20022_ch_force_sepa") or "False"
        )
        force_sepa = consteq(force_sepa, "True")
        for line in self:
            line.is_sepa_ct_payment_method = line.code == "sepa_ct" or (
                line.code == "iso20022_ch" and force_sepa
            )

    @api.depends("bank_account_id.account_number", "journal_id.company_id.country_id")
    def _compute_sepa_pain_version(self) -> None:
        for line in self:
            iban = normalize_iban(line.bank_account_id.account_number or "")
            country_code = iban[:2] if len(iban) >= 2 else False
            if not country_code and line.bank_account_id.partner_id:
                country_code = line.bank_account_id.partner_id.country_id.code
            if not country_code:
                country_code = line.journal_id.company_id.country_id.code
            if country_code == "DE":
                line.sepa_pain_version = "pain.001.001.03.de"
            elif country_code == "AT":
                line.sepa_pain_version = "pain.001.001.03.austrian.004"
            else:
                # Preserve a manual pain.001.001.03 choice.
                if not line.sepa_pain_version or \
                        line.sepa_pain_version != "pain.001.001.03":
                    line.sepa_pain_version = "pain.001.001.09"