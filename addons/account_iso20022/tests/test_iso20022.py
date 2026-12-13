# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
from datetime import date

from lxml import etree
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged

from ..models.iso20022_text import (
    clean_bic,
    epc_sanitize_text,
    is_swiss_qr_iban,
    normalize_iban,
)


@tagged('post_install', '-at_install')
class TestIso20022(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.companies = cls.env["res.company"].search([])
        cls.company = cls.env.company
        cls.company.write({
            "iso20022_initiating_party_name": "Test Company",
            "iso20022_orgid_id": "0123456789",
            "iso20022_orgid_issr": "BCE-KBO",
        })
        cls.partner = cls.company.partner_id
        cls.partner.write({"name": "Test Debtor Partner"})
        eur = cls.env.ref("base.EUR")
        eur.active = True
        cls.journal = cls.env["account.journal"].create({
            "name": "SEPA Bank Journal",
            "type": "bank",
            "code": "SBNK",
            "currency_id": eur.id,
            "bank_account_id": cls.env["res.partner.bank"].create({
                "account_number": "BE68539007547034",
                "partner_id": cls.partner.id,
                "bank_bic": "GKCCBEBB",
                "company_id": cls.company.id,
            }).id,
        })
        sepa_pm = cls.env.ref("account_iso20022.account_payment_method_sepa_ct")
        cls.sepa_ct_method_line = cls.journal.outbound_payment_method_line_ids.filtered(
            lambda ln: ln.code == "sepa_ct"
        )[:1] or cls.env["account.payment.method.line"].create({
            "payment_method_id": sepa_pm.id,
            "journal_id": cls.journal.id,
        })
        generic_pm = cls.env.ref("account_iso20022.account_payment_method_iso20022")
        cls.generic_method_line = cls.env[
            "account.payment.method.line"
        ].create({
            "payment_method_id": generic_pm.id,
            "journal_id": cls.journal.id,
        })
        cls.creditor = cls.env["res.partner"].create({
            "name": "Creditor Ünicör ß AG",
            "city": "Brussels",
            "country_id": cls.env.ref("base.be").id,
            "street": "Rue de la Loi 1",
            "zip": "1000",
        })
        cls.creditor_bank = cls.env["res.partner.bank"].create({
            "account_number": "FR7630006000011234567890189",
            "partner_id": cls.creditor.id,
            "bank_bic": "AGFRFRRFXXX",
            "company_id": cls.company.id,
        })

    def _create_payment(self, method_line, amount=100.0):
        return self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.creditor.id,
            "amount": amount,
            "currency_id": self.journal.currency_id.id or self.company.currency_id.id,
            "journal_id": self.journal.id,
            "payment_method_line_id": method_line.id,
            "date": date.today(),
        })

    # ------------------------------------------------------------------
    # Text utils
    # ------------------------------------------------------------------
    def test_epc_transliteration(self):
        self.assertEqual(epc_sanitize_text("Müller"), "Mueller")
        self.assertEqual(epc_sanitize_text("Straße"), "Strasse")
        self.assertEqual(epc_sanitize_text("ÆØÅ"), "AeOeAa")
        self.assertEqual(epc_sanitize_text("Łódź"), "Lodz")
        self.assertEqual(epc_sanitize_text("Şükrü"), "Suekrue")
        self.assertEqual(epc_sanitize_text("Жак"), "Zhak")
        self.assertEqual(epc_sanitize_text("Te$t!ng"), "Tetng")

    def test_iban_bic_normalization(self):
        self.assertEqual(normalize_iban("be68 5390 0754 7034"), "BE68539007547034")
        self.assertEqual(clean_bic("GKCC BEBB XXX"), "GKCCBEBB")
        self.assertEqual(clean_bic("GKCCBEBB"), "GKCCBEBB")

    def test_swiss_qr_iban(self):
        # IID 00791 -> normal CH IBAN, not a QR-IBAN
        self.assertFalse(is_swiss_qr_iban("CH5000791123000889012"))
        # IID 30863 -> QR-IBAN (30000..31999)
        self.assertTrue(is_swiss_qr_iban("CH4430863000001234567"))
        self.assertFalse(is_swiss_qr_iban("FR7630006000011234567890189"))

    # ------------------------------------------------------------------
    # Post-init hook & defaults
    # ------------------------------------------------------------------
    def test_post_init_hook_backfills_names(self):
        from .. import init_initiating_party_names
        company2 = self.env["res.company"].create({"name": "Zoë Test"})
        company2.iso20022_initiating_party_name = False
        init_initiating_party_names(self.env)
        company2.invalidate_recordset()
        # "Zoë Test" -> NFKD accent folding -> "Zoe Test"
        self.assertEqual(company2.iso20022_initiating_party_name, "Zoe Test")

    def test_belgian_defaults(self):
        be_company = self.env["res.company"].create({
            "name": "BE Company",
            "country_id": self.env.ref("base.be").id,
        })
        be_company.partner_id.vat = "BE0477472701"
        self.assertEqual(be_company.iso20022_orgid_id, "0477472701")
        self.assertEqual(be_company.iso20022_orgid_issr, "KBO-BCE")

    def test_sepa_pain_version_autodetection(self):
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref("account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        de_account = self.env["res.partner.bank"].create({
            "account_number": "DE89370400440532013000",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        # the journal bank account drives the detection
        self.journal.bank_account_id = de_account
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.03.de")
        at_account = self.env["res.partner.bank"].create({
            "account_number": "AT611904300234573201",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = at_account
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.03.austrian.004")
        fr_account = self.env["res.partner.bank"].create({
            "account_number": "FR7630006000011234567890189",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = fr_account
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.09")

    # ------------------------------------------------------------------
    # XML generation & XSD validation
    # ------------------------------------------------------------------
    def _generate(self, method_line, batch_booking=False):
        payment = self._create_payment(method_line)
        journal = self.journal
        xml_bytes = journal.create_iso20022_credit_transfer(
            payment, method_line.code, batch_booking=batch_booking,
        )
        return payment, xml_bytes

    def test_generate_pain_001_09_and_validate(self):
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        self.assertTrue(root.nsmap[None].endswith("pain.001.001.09"))
        # UETR present
        uetr = root.findall(".//d:UETR", ns)
        self.assertTrue(uetr)
        self.assertEqual(len(uetr[0].text.replace("-", "")), 32)
        # BICFI used in .09
        self.assertTrue(root.findall(".//d:BICFI", ns))
        # Structured postal address
        self.assertTrue(root.findall(".//d:PstlAdr/d:Ctry", ns))
        self.journal.validate_iso20022_xml(
            xml_bytes, "iso20022", "pain.001.001.09")

    def test_generate_pain_001_03_and_validate(self):
        de_account = self.env["res.partner.bank"].create({
            "account_number": "DE89370400440532013000",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = de_account
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref("account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.03.de")
        payment, xml_bytes = self._generate(line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"}
        # <BIC> (not BICFI), direct ReqdExctnDt
        self.assertTrue(root.findall(".//d:BIC", ns))
        self.assertFalse(root.findall(".//d:BICFI", ns))
        reqd = root.find(".//d:ReqdExctnDt", ns)
        self.assertTrue(reqd.text and reqd.text.count("-") == 2)
        self.journal.validate_iso20022_xml(
            xml_bytes, "sepa_ct", "pain.001.001.03.de")

    def test_batch_booking_flag(self):
        payment, xml_bytes = self._generate(
            self.generic_method_line, batch_booking=True)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        btch = root.find(".//d:BtchBookg", ns)
        self.assertIsNotNone(btch)
        self.assertEqual(btch.text, "true")

    def test_lei_in_output(self):
        # set LEI on the company partner through the field
        self.company.partner_id.iso20022_lei = "5493001KJTIIGC8Y1R12"
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        leis = root.findall(".//d:LEI", ns)
        self.assertTrue(leis)
        self.assertEqual(leis[0].text, "5493001KJTIIGC8Y1R12")

    def test_strd_third_party(self):
        self.creditor_bank.is_third_party = True
        third = self.env["res.partner"].create({"name": "Benédiction"})
        self.creditor_bank.third_party_beneficiary_id = third.id
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        strd = root.findall(".//d:Strd", ns)
        self.assertTrue(strd)

    def test_swiss_qr_iban_qrr(self):
        from ..models.iso20022_text import is_swiss_qr_iban
        qr_iban = "CH4430863000001234567"
        bank_account = self.env["res.partner.bank"].create({
            "account_number": qr_iban,
            "partner_id": self.creditor.id,
            "bank_bic": "UBSWCHZH80A",
            "company_id": self.company.id,
        })
        self.assertTrue(self.journal._is_bank_account_qr_iban(bank_account))
        self.assertTrue(is_swiss_qr_iban(qr_iban))

    def test_us_aba_routing(self):
        us_journal = self.env["account.journal"].create({
            "name": "US Bank",
            "type": "bank",
            "code": "USBK",
            "currency_id": self.env.ref("base.USD").id,
            "bank_account_id": self.env["res.partner.bank"].create({
                "account_number": "US1234567890",
                "partner_id": self.partner.id,
                "bank_bic": "USBACH22XXX",
                "clearing_number": "021000021",
                "company_id": self.company.id,
            }).id,
        })
        us_pm = self.env.ref("account_iso20022.account_payment_method_iso20022_us")
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": us_pm.id,
            "journal_id": us_journal.id,
        })
        us_creditor_bank = self.env["res.partner.bank"].create({
            "account_number": "US9876543210",
            "partner_id": self.creditor.id,
            "bank_bic": "CHASUS33XXX",
            "clearing_number": "021000021",
            "company_id": self.company.id,
        })
        payment = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.creditor.id,
            "partner_bank_id": us_creditor_bank.id,
            "amount": 50.0,
            "currency_id": self.env.ref("base.USD").id,
            "journal_id": us_journal.id,
            "payment_method_line_id": line.id,
            "date": date.today(),
        })
        xml_bytes = us_journal.create_iso20022_credit_transfer(
            payment, "iso20022_us")
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        mmbid = root.find(".//d:ClrSysMmbId/d:MmbId", ns)
        self.assertIsNotNone(mmbid)
        self.assertEqual(mmbid.text, "021000021")
        sysid = root.find(".//d:ClrSysMmbId/d:ClrSysId", ns)
        self.assertEqual(sysid.text, "USABA")

    # ------------------------------------------------------------------
    # Batch payments
    # ------------------------------------------------------------------
    def _create_batch(self, payments, code="sepa_ct"):
        return self.env["account.batch.payment"].create({
            "batch_type": "outbound",
            "journal_id": self.journal.id,
            "payment_ids": [(6, 0, payments.ids)],
        })

    def test_mixed_pain_version_constraint(self):
        de_account = self.env["res.partner.bank"].create({
            "account_number": "DE89370400440532013000",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = de_account
        line_de = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref("account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        line_de.sepa_pain_version = "pain.001.001.03.de"
        fr_account = self.env["res.partner.bank"].create({
            "account_number": "FR7630006000011234567890189",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = fr_account
        line_fr = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref("account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        line_fr.sepa_pain_version = "pain.001.001.09"
        pay1 = self._create_payment(line_de)
        pay2 = self._create_payment(line_fr)
        with self.assertRaises((UserError, ValidationError)):
            self._create_batch(pay1 | pay2)

    def test_invalid_sct_partners(self):
        incomplete = self.env["res.partner"].create({"name": "No Address"})
        incomplete_bank = self.env["res.partner.bank"].create({
            "account_number": "FR7630006000011234567890189",
            "partner_id": incomplete.id,
            "company_id": self.company.id,
        })
        pay = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": incomplete.id,
            "amount": 10.0,
            "currency_id": self.journal.currency_id.id or self.company.currency_id.id,
            "journal_id": self.journal.id,
            "payment_method_line_id": self.sepa_ct_method_line.id,
            "partner_bank_id": incomplete_bank.id,
            "date": date.today(),
        })
        batch = self._create_batch(pay)
        self.assertIn(incomplete, batch.invalid_sct_partners_ids)
        # the complete creditor is not flagged
        full_pay = self._create_payment(self.sepa_ct_method_line)
        batch2 = self._create_batch(full_pay)
        self.assertNotIn(self.creditor, batch2.invalid_sct_partners_ids)

    def test_generate_export_file(self):
        payment = self._create_payment(self.generic_method_line)
        batch = self.env["account.batch.payment"].create({
            "batch_type": "outbound",
            "journal_id": self.journal.id,
            "payment_ids": [(6, 0, payment.ids)],
        })
        res = batch._generate_export_file()
        data, filename = res["file"], res["filename"]
        self.assertTrue(data)
        self.assertTrue(filename.endswith(".xml"))
        self.assertTrue(filename.startswith("PAIN-"))
        # decoded content is valid xml
        etree.fromstring(base64.b64decode(data))

    def test_action_sepa_ct_to_send(self):
        self.journal.action_sepa_ct_to_send()

    def test_priority_and_charge_bearer(self):
        payment = self._create_payment(self.generic_method_line)
        self.assertIn(payment.iso20022_priority,
                      ["NORM", "HIGH", "URGP", "SVDA"])
        self.assertEqual(sorted(payment.available_iso20022_priority),
                         ["HIGH", "NORM", "SVDA", "URGP"])
        sepa_payment = self._create_payment(self.sepa_ct_method_line)
        self.assertEqual(sepa_payment.available_iso20022_priority,
                         ["NORM", "HIGH"])
        self.assertEqual(sepa_payment.iso20022_charge_bearer, "SLEV")