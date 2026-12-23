# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged


def _compute_creditor_id(country, business_code, national):
    reordered = f"{national.upper()}{country.upper()}00"
    digits = "".join(str(ord(c) - 55) if c.isalpha() else c for c in reordered)
    chk = 98 - (int(digits) % 97)
    return f"{country.upper()}{chk:02d}{business_code}{national}"


@tagged("post_install", "-at_install")
class TestPaymentSepaDirectDebit(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref("base.EUR")
        cls.usd = cls.env.ref("base.USD")
        cls.eur.active = True
        cls.belgium = cls.env.ref("base.be")
        cls.us = cls.env.ref("base.us")
        cls.creditor_id = _compute_creditor_id("BE", "ZZZ", "0987654321")

        cls.company = cls.env["res.company"].create(
            {
                "name": "Portal SEPA BV",
                "currency_id": cls.eur.id,
                "country_id": cls.belgium.id,
                "city": "Brussels",
            }
        )
        cls.env.user.company_ids = [(4, cls.company.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.company.sudo().write({"currency_id": cls.eur.id})

        cls.comp_bank = cls.env["res.partner.bank"].create(
            {
                "account_number": "BE68539007547034",
                "partner_id": cls.company.partner_id.id,
                "company_id": cls.company.id,
            }
        )
        cls.sdd_journal = (
            cls.env["account.journal"]
            .with_company(cls.company)
            .create(
                {
                    "name": "Online SEPA Bank",
                    "type": "bank",
                    "code": "OSBK",
                    "company_id": cls.company.id,
                    "currency_id": cls.eur.id,
                    "bank_account_id": cls.comp_bank.id,
                }
            )
        )
        cls.provider = (
            cls.env["payment.provider"]
            .sudo()
            .search(
                [
                    ("code", "=", "custom"),
                    ("custom_mode", "=", "sepa_direct_debit"),
                    ("company_id", "=", cls.company.id),
                ],
                limit=1,
            )
        )
        if not cls.provider:
            base_prov = cls.env.ref("payment.payment_provider_sepa_direct_debit").sudo()
            cls.provider = base_prov.copy(
                {
                    "company_id": cls.company.id,
                    "is_live": False,
                    "is_published": False,
                }
            )
        cls.pm = cls.provider.payment_method_ids.filtered(lambda m: m.code == "sepa_direct_debit")[
            :1
        ]
        if not cls.pm:
            cls.pm = (
                cls.env["payment.method"]
                .sudo()
                .create(
                    {
                        "name": "SEPA Direct Debit",
                        "code": "sepa_direct_debit",
                        "provider_id": cls.provider.id,
                        "support_tokenization": True,
                        "active": True,
                    }
                )
            )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Lumiere Design SAS",
                "is_company": True,
                "country_id": cls.env.ref("base.fr").id,
                "city": "Paris",
                "email": "lumiere@example.com",
            }
        )

    def _post_jsonrpc(self, path, params):
        payload = {"jsonrpc": "2.0", "method": "call", "params": params, "id": 1}
        resp = self.url_open(
            path,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        return resp

    def test_01_provider_constraints_and_availability(self):
        """Scenario A16: SEPA country/Creditor ID/IBAN Live guards, EUR-only, no validation."""
        # Non-SEPA country rejected
        with self.assertRaises(ValidationError):
            self.provider.available_country_ids = [(6, 0, [self.us.id])]

        # Live without Creditor ID rejected
        self.company.sdd_creditor_identifier = False
        self.provider.journal_id = self.sdd_journal
        with self.assertRaises(ValidationError):
            self.provider.is_live = True

        # Live without IBAN journal rejected
        self.company.sdd_creditor_identifier = self.creditor_id
        non_iban_bank = self.env["res.partner.bank"].create(
            {
                "account_number": "999888777",
                "partner_id": self.company.partner_id.id,
                "company_id": self.company.id,
            }
        )
        non_iban_journal = (
            self.env["account.journal"]
            .with_company(self.company)
            .create(
                {
                    "name": "Non-IBAN Bank",
                    "type": "bank",
                    "code": "NIBK",
                    "company_id": self.company.id,
                    "bank_account_id": non_iban_bank.id,
                }
            )
        )
        self.provider.journal_id = non_iban_journal
        with self.assertRaises(ValidationError):
            self.provider.is_live = True

        # Valid configuration activates Live & Published
        sepa_zone = self.env.ref("base.sepa_zone")
        self.provider.write(
            {
                "journal_id": self.sdd_journal.id,
                "available_country_ids": [(6, 0, sepa_zone.country_ids.ids)],
                "available_currency_ids": [(6, 0, [self.eur.id])],
                "is_live": True,
                "is_published": True,
            }
        )
        self.assertEqual(self.provider._get_code(), "sepa_direct_debit")
        self.assertTrue(self.provider._is_tokenization_required())

        # Available for EUR, excluded for USD and validation-only flows
        avail_eur = self.env["payment.provider"]._find_available_providers(
            self.company.id, self.partner.id, 100.0, currency_id=self.eur.id
        )
        self.assertIn(self.provider, avail_eur)
        avail_usd = self.env["payment.provider"]._find_available_providers(
            self.company.id, self.partner.id, 100.0, currency_id=self.usd.id
        )
        self.assertNotIn(self.provider, avail_usd)
        avail_val = self.env["payment.provider"]._find_available_providers(
            self.company.id, self.partner.id, 0.0, currency_id=self.eur.id, is_validation=True
        )
        self.assertNotIn(self.provider, avail_val)

    def test_02_checkout_endpoint_statement_confirm_token_and_archive(self):
        """Scenarios A17, A18: set_mandate RPC, statement matching cron, token reuse & archive."""
        self.company.sdd_creditor_identifier = self.creditor_id
        self.provider.write(
            {
                "journal_id": self.sdd_journal.id,
                "available_currency_ids": [(6, 0, [self.eur.id])],
                "is_live": True,
                "is_published": True,
            }
        )
        tx = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "reference": "INV/SDD/ONLINE/001",
                    "amount": 950.0,
                    "currency_id": self.eur.id,
                    "partner_id": self.partner.id,
                    "operation": "online_direct",
                }
            )
        )
        token_str = payment_utils.generate_access_token(tx.id, env=self.env)

        # Invalid access token -> NotFound (HTTP 404 or JSON-RPC NotFound error)
        resp_404 = self._post_jsonrpc(
            "/payment/sepa_direct_debit/set_mandate",
            {
                "reference": tx.reference,
                "iban": "FR7630006000011234567890189",
                "access_token": "bad",
            },
        )
        self.assertTrue(
            resp_404.status_code == 404
            or (
                "error" in resp_404.json()
                and "NotFound" in resp_404.json()["error"].get("data", {}).get("name", "")
            )
        )

        # A token generated from the transaction reference is rejected
        ref_based_token = payment_utils.generate_access_token(tx.reference, env=self.env)
        resp_ref = self._post_jsonrpc(
            "/payment/sepa_direct_debit/set_mandate",
            {
                "reference": tx.reference,
                "iban": "FR76 3000 6000 0112 3456 7890 189",
                "access_token": ref_based_token,
            },
        )
        self.assertTrue(
            resp_ref.status_code == 404
            or (
                "error" in resp_ref.json()
                and "NotFound" in resp_ref.json()["error"].get("data", {}).get("name", "")
            )
        )
        # A token generated for another transaction is rejected
        other_tx = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "reference": "INV/SDD/ONLINE/OTHER",
                    "amount": 100.0,
                    "currency_id": self.eur.id,
                    "partner_id": self.partner.id,
                    "operation": "online_direct",
                }
            )
        )
        other_token = payment_utils.generate_access_token(other_tx.id, env=self.env)
        resp_other = self._post_jsonrpc(
            "/payment/sepa_direct_debit/set_mandate",
            {
                "reference": tx.reference,
                "iban": "FR76 3000 6000 0112 3456 7890 189",
                "access_token": other_token,
            },
        )
        self.assertTrue(
            resp_other.status_code == 404
            or (
                "error" in resp_other.json()
                and "NotFound" in resp_other.json()["error"].get("data", {}).get("name", "")
            )
        )

        # Invalid IBAN -> error without creating mandate
        before_cnt = self.env["account.direct.debit.mandate"].search_count([])
        resp_bad = self._post_jsonrpc(
            "/payment/sepa_direct_debit/set_mandate",
            {"reference": tx.reference, "iban": "INVALID-IBAN", "access_token": token_str},
        )
        self.assertIn("error", resp_bad.json())
        self.assertEqual(self.env["account.direct.debit.mandate"].search_count([]), before_cnt)

        # Valid IBAN -> Draft mandate created, tx becomes pending
        resp_ok = self._post_jsonrpc(
            "/payment/sepa_direct_debit/set_mandate",
            {
                "reference": tx.reference,
                "iban": "FR76 3000 6000 0112 3456 7890 189",
                "access_token": token_str,
            },
        )
        body = resp_ok.json()
        self.assertIn("result", body)
        tx.invalidate_recordset()
        self.assertEqual(tx.state, "pending")
        mandate = tx.mandate_id
        self.assertTrue(mandate)
        self.assertEqual(mandate.state, "draft")

        # Matching EUR bank statement line confirms tx, activates mandate, creates token
        self.env["account.bank.statement.line"].sudo().with_company(self.company).create(
            {
                "journal_id": self.sdd_journal.id,
                "payment_ref": tx.reference,
                "partner_id": self.partner.id,
                "account_number": "FR7630006000011234567890189",
                "amount": 950.0,
            }
        )
        confirmed = self.env["account.bank.statement.line"]._cron_confirm_sepa_transactions()
        self.assertGreaterEqual(confirmed, 1)
        tx.invalidate_recordset()
        mandate.invalidate_recordset()
        self.assertEqual(tx.state, "done")
        self.assertEqual(mandate.state, "active")
        self.assertTrue(mandate.message_main_attachment_id)

        tok = tx.token_id
        self.assertTrue(tok and tok.active)
        self.assertEqual(tok.sdd_mandate_id, mandate)
        self.assertIn("FR76", tok._build_display_name())

        # Subsequent token payment confirms immediately while mandate active
        tx2 = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "token_id": tok.id,
                    "reference": "INV/SDD/TOKEN/002",
                    "amount": 400.0,
                    "currency_id": self.eur.id,
                    "partner_id": self.partner.id,
                    "operation": "online_token",
                }
            )
        )
        tx2._send_payment_request()
        self.assertEqual(tx2.state, "done")
        self.assertEqual(tx2.mandate_id, mandate)

        # Pre-create a draft token tx to verify closed-mandate _send_payment_request error path
        tx3 = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "token_id": tok.id,
                    "reference": "INV/SDD/TOKEN/003",
                    "amount": 100.0,
                    "currency_id": self.eur.id,
                    "partner_id": self.partner.id,
                    "operation": "online_token",
                }
            )
        )

        # Closing mandate archives linked token and blocks both new & pending token charges
        mandate.action_close_mandate()
        tok.invalidate_recordset()
        self.assertFalse(tok.active)

        tx3._send_payment_request()
        self.assertEqual(tx3.state, "error")

        with self.assertRaises(ValidationError):
            self.env["payment.transaction"].sudo().create(
                {
                    "provider_id": self.provider.id,
                    "payment_method_id": self.pm.id,
                    "token_id": tok.id,
                    "reference": "INV/SDD/TOKEN/004",
                    "amount": 50.0,
                    "currency_id": self.eur.id,
                    "partner_id": self.partner.id,
                    "operation": "online_token",
                }
            )
