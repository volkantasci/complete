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
    sanitize_us_instr_id,
    validate_bic_format,
)

NS_09 = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"
NS_03 = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"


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

    def _create_payment(self, method_line, amount=100.0,
                        partner_bank_id="creditor", memo=None):
        vals = {
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.creditor.id,
            "amount": amount,
            "currency_id": (
                self.journal.currency_id.id or self.company.currency_id.id
            ),
            "journal_id": self.journal.id,
            "payment_method_line_id": method_line.id,
            "date": date.today(),
        }
        if partner_bank_id == "creditor":
            vals["partner_bank_id"] = self.creditor_bank.id
        elif partner_bank_id:
            vals["partner_bank_id"] = partner_bank_id
        if memo:
            vals["memo"] = memo
        return self.env["account.payment"].create(vals)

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
        # A3: generic iso20022 flavour validated offline against the
        # authentic pain.001.001.09 schema.
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        self.assertTrue(root.nsmap[None].endswith("pain.001.001.09"))
        pmt_infs = root.findall(".//d:PmtInf", ns)
        self.assertTrue(pmt_infs)
        for pmt_inf in pmt_infs:
            # PmtMtd is always TRF and BtchBookg sits inside PmtInf.
            self.assertEqual(pmt_inf.find("d:PmtMtd", ns).text, "TRF")
            self.assertIsNotNone(pmt_inf.find("d:BtchBookg", ns))
        self.assertIsNone(root.find(".//d:GrpHdr/d:BtchBookg", ns))
        # A single <ReqdExctnDt> wrapping exactly one <Dt> ISO date.
        reqd = pmt_infs[0].find("d:ReqdExctnDt", ns)
        self.assertIsNotNone(reqd)
        dts = reqd.findall("d:Dt", ns)
        self.assertEqual(len(dts), 1)
        self.assertRegex(dts[0].text or "", r"^\d{4}-\d{2}-\d{2}$")
        # Debtor account IBAN and debtor agent BICFI.
        iban = root.find(".//d:DbtrAcct/d:Id/d:IBAN", ns)
        self.assertIsNotNone(iban)
        self.assertEqual(iban.text, "BE68539007547034")
        dbtr_agt_bic = root.find(".//d:DbtrAgt/d:FinInstnId/d:BICFI", ns)
        self.assertIsNotNone(dbtr_agt_bic)
        self.assertEqual(dbtr_agt_bic.text, "GKCCBEBB")
        # BICFI (not BIC) is the .09 BIC tag.
        self.assertTrue(root.findall(".//d:BICFI", ns))
        self.assertFalse(root.findall(".//d:BIC", ns))
        # Transaction carries <Amt><InstdAmt Ccy="EUR">100.00</InstdAmt>.
        instd = root.find(".//d:CdtTrfTxInf/d:Amt/d:InstdAmt", ns)
        self.assertIsNotNone(instd)
        self.assertEqual(instd.get("Ccy"), "EUR")
        self.assertEqual(instd.text, "100.00")
        # Creditor agent BICFI and creditor account IBAN.
        cdtr_agt = root.find(
            ".//d:CdtTrfTxInf/d:CdtrAgt/d:FinInstnId/d:BICFI", ns)
        self.assertIsNotNone(cdtr_agt)
        self.assertEqual(cdtr_agt.text, "AGFRFRRF")
        cdtr_iban = root.find(".//d:CdtTrfTxInf/d:CdtrAcct/d:Id/d:IBAN", ns)
        self.assertEqual(cdtr_iban.text, "FR7630006000011234567890189")
        # Structured postal address: StrtNm/BldgNb/PstCd/TwnNm/Ctry and
        # ZERO AdrLine anywhere in the document.
        pstl = root.find(".//d:CdtTrfTxInf/d:Cdtr/d:PstlAdr", ns)
        self.assertIsNotNone(pstl)
        self.assertEqual(pstl.find("d:StrtNm", ns).text, "Rue de la Loi")
        self.assertEqual(pstl.find("d:BldgNb", ns).text, "1")
        self.assertEqual(pstl.find("d:PstCd", ns).text, "1000")
        self.assertEqual(pstl.find("d:TwnNm", ns).text, "Brussels")
        self.assertEqual(pstl.find("d:Ctry", ns).text, "BE")
        self.assertFalse(root.findall(".//d:AdrLine", ns))
        # UUID4 UETR for the generic iso20022 method.
        uetr = root.findall(".//d:UETR", ns)
        self.assertTrue(uetr)
        self.assertEqual(len(uetr[0].text.replace("-", "")), 32)
        self.assertEqual(uetr[0].text[14], "4")
        self.journal.validate_iso20022_xml(
            xml_bytes, "iso20022", "pain.001.001.09")

    def test_generate_pain_001_03_and_validate(self):
        # A4: German sepa_ct flavour validated offline against the
        # authentic pain.001.001.03 schema.
        de_account = self.env["res.partner.bank"].create({
            "account_number": "DE89370400440532013000",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = de_account
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref(
                "account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.03.de")
        payment, xml_bytes = self._generate(line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_03}
        self.assertTrue(root.nsmap[None].endswith("pain.001.001.03"))
        # <BIC> tag (never BICFI in the .03 schema).
        self.assertTrue(root.findall(".//d:BIC", ns))
        self.assertFalse(root.findall(".//d:BICFI", ns))
        # Direct ISO date in ReqdExctnDt (no <Dt> wrapper).
        reqd = root.find(".//d:PmtInf/d:ReqdExctnDt", ns)
        self.assertTrue(reqd.text and reqd.text.count("-") == 2)
        self.assertFalse(reqd.findall("d:Dt", ns))
        # Unstructured AdrLine only (NO StrtNm) for the .03 flavour.
        pstl = root.find(".//d:CdtTrfTxInf/d:Cdtr/d:PstlAdr", ns)
        self.assertIsNotNone(pstl)
        self.assertTrue(pstl.findall("d:AdrLine", ns))
        self.assertFalse(pstl.findall("d:StrtNm", ns))
        self.journal.validate_iso20022_xml(
            xml_bytes, "sepa_ct", "pain.001.001.03.de")
        # German NOTPROVIDED fallback when the creditor BIC is absent.
        self.creditor_bank.bank_bic = False
        payment2, xml_bytes2 = self._generate(line)
        root2 = etree.fromstring(xml_bytes2)
        fin = root2.find(".//d:CdtTrfTxInf/d:CdtrAgt/d:FinInstnId", ns)
        self.assertIsNotNone(fin)
        self.assertIsNone(fin.find("d:BIC", ns))
        other = fin.find("d:Othr/d:Id", ns)
        self.assertIsNotNone(other)
        self.assertEqual(other.text, "NOTPROVIDED")
        self.journal.validate_iso20022_xml(
            xml_bytes2, "sepa_ct", "pain.001.001.03.de")

    def test_austrian_pain_03_omits_issr(self):
        # A4: the Austrian profile omits <Issr> inside <InitgPty>.
        at_account = self.env["res.partner.bank"].create({
            "account_number": "AT611904300234573201",
            "partner_id": self.company.partner_id.id,
            "company_id": self.company.id,
        })
        self.journal.bank_account_id = at_account
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": self.env.ref(
                "account_iso20022.account_payment_method_sepa_ct").id,
            "journal_id": self.journal.id,
        })
        line.invalidate_recordset()
        self.assertEqual(
            line.sepa_pain_version, "pain.001.001.03.austrian.004")
        payment, xml_bytes = self._generate(line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_03}
        initg = root.find(".//d:GrpHdr/d:InitgPty", ns)
        self.assertIsNotNone(initg)
        self.assertIsNotNone(initg.find("d:Nm", ns))
        otr = initg.find("d:Id/d:OrgId/d:Othr", ns)
        self.assertIsNotNone(otr)
        self.assertEqual(otr.find("d:Id", ns).text, "0123456789")
        self.assertIsNone(otr.find("d:Issr", ns))
        self.journal.validate_iso20022_xml(
            xml_bytes, "sepa_ct", "pain.001.001.03.austrian.004")

    def test_batch_booking_flag(self):
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        btch = root.find(".//d:PmtInf/d:BtchBookg", ns)
        self.assertIsNotNone(btch)
        self.assertEqual(btch.text, "false")
        payment2, xml_bytes2 = self._generate(
            self.generic_method_line, batch_booking=True)
        root2 = etree.fromstring(xml_bytes2)
        btch2 = root2.find(".//d:PmtInf/d:BtchBookg", ns)
        self.assertIsNotNone(btch2)
        self.assertEqual(btch2.text, "true")
        self.assertIsNone(root2.find(".//d:GrpHdr/d:BtchBookg", ns))

    def test_lei_in_output(self):
        # set LEI on the company partner through the field
        self.company.partner_id.iso20022_lei = "5493001KJTIIGC8Y1R12"
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
        leis = root.findall(".//d:LEI", ns)
        self.assertTrue(leis)
        self.assertEqual(leis[0].text, "5493001KJTIIGC8Y1R12")

    def test_belgian_third_party_beneficiary(self):
        # A6: a third-party beneficiary swaps <Cdtr><Nm> and
        # <Cdtr><PstlAdr> to the beneficiary partner.
        third = self.env["res.partner"].create({
            "name": "Benédiction",
            "street": "Meir 66",
            "zip": "2000",
            "city": "Antwerp",
            "country_id": self.env.ref("base.be").id,
        })
        self.creditor_bank.write({
            "holder_name": "Someone Else",
            "is_third_party": True,
            "third_party_beneficiary_id": third.id,
        })
        payment, xml_bytes = self._generate(self.generic_method_line)
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        cdtr = root.find(".//d:CdtTrfTxInf/d:Cdtr", ns)
        self.assertIsNotNone(cdtr)
        self.assertEqual(cdtr.find("d:Nm", ns).text, "Benediction")
        pstl = cdtr.find("d:PstlAdr", ns)
        self.assertIsNotNone(pstl)
        self.assertEqual(pstl.find("d:StrtNm", ns).text, "Meir")
        self.assertEqual(pstl.find("d:BldgNb", ns).text, "66")
        self.assertEqual(pstl.find("d:PstCd", ns).text, "2000")
        self.assertEqual(pstl.find("d:TwnNm", ns).text, "Antwerp")
        self.assertEqual(pstl.find("d:Ctry", ns).text, "BE")
        # The payment is still credited on the bank account IBAN.
        iban = root.find(".//d:CdtTrfTxInf/d:CdtrAcct/d:Id/d:IBAN", ns)
        self.assertEqual(iban.text, "FR7630006000011234567890189")
        self.journal.validate_iso20022_xml(
            xml_bytes, "iso20022", "pain.001.001.09")

    def test_structured_remittance_scor_iso(self):
        # A3: an ISO 11649 RF reference becomes a SCOR/ISO <Strd>.
        payment = self._create_payment(
            self.generic_method_line, memo="RF18539007547034")
        xml_bytes = self.journal.create_iso20022_credit_transfer(
            payment, "iso20022")
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        strd = root.find(".//d:CdtTrfTxInf/d:RmtInf/d:Strd", ns)
        self.assertIsNotNone(strd)
        cdor = strd.find("d:CdtrRefInf/d:Tp/d:CdOrPrtry", ns)
        self.assertIsNotNone(cdor)
        self.assertEqual(cdor.find("d:Cd", ns).text, "SCOR")
        self.assertEqual(strd.find("d:CdtrRefInf/d:Tp/d:Issr", ns).text,
                         "ISO")
        self.assertEqual(
            strd.find("d:CdtrRefInf/d:Ref", ns).text, "RF18539007547034")
        # No <Ustrd> next to a structured reference.
        self.assertIsNone(strd.getparent().find("d:Ustrd", ns))

    def test_structured_remittance_be_bba(self):
        # A Belgian mod 97 structured communication becomes SCOR/BBA.
        payment = self._create_payment(
            self.generic_method_line, memo="+123/4567/89002+")
        xml_bytes = self.journal.create_iso20022_credit_transfer(
            payment, "iso20022")
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        strd = root.find(".//d:CdtTrfTxInf/d:RmtInf/d:Strd", ns)
        self.assertIsNotNone(strd)
        cdor = strd.find("d:CdtrRefInf/d:Tp/d:CdOrPrtry", ns)
        self.assertEqual(cdor.find("d:Cd", ns).text, "SCOR")
        self.assertEqual(strd.find("d:CdtrRefInf/d:Tp/d:Issr", ns).text,
                         "BBA")
        self.assertEqual(
            strd.find("d:CdtrRefInf/d:Ref", ns).text, "123456789002")

    def test_epc_sanitized_ustrd(self):
        # A3: <Ustrd> is EPC-sanitized (transliteration, stripped symbols).
        payment = self._create_payment(
            self.generic_method_line, memo="Facture 50% Ünicör")
        xml_bytes = self.journal.create_iso20022_credit_transfer(
            payment, "iso20022")
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        ustrd = root.find(".//d:CdtTrfTxInf/d:RmtInf/d:Ustrd", ns)
        self.assertIsNotNone(ustrd)
        self.assertEqual(ustrd.text, "Facture 50 Uenicoer")
        self.assertNotIn("%", ustrd.text)

    def test_swiss_qr_iban_qrr(self):
        qr_iban = "CH4430863000001234567"
        bank_account = self.env["res.partner.bank"].create({
            "account_number": qr_iban,
            "partner_id": self.creditor.id,
            "bank_bic": "UBSWCHZH80A",
            "company_id": self.company.id,
        })
        self.assertTrue(self.journal._is_bank_account_qr_iban(bank_account))
        self.assertTrue(is_swiss_qr_iban(qr_iban))

    def test_swiss_iso20022_ch_qrr(self):
        # A5: Swiss flavour — 27-char zero-padded QRR reference, debtor
        # <Id> stripped, NURG service level and journal charge bearer.
        qr_bank = self.env["res.partner.bank"].create({
            "account_number": "CH4430863000001234567",
            "partner_id": self.creditor.id,
            "bank_bic": "UBSWCHZH80A",
            "company_id": self.company.id,
        })
        ch_pm = self.env.ref("account_iso20022.account_payment_method_iso20022_ch")
        ch_journal = self.env["account.journal"].create({
            "name": "CH Bank",
            "type": "bank",
            "code": "CHBK",
            "currency_id": self.env.ref("base.CHF").id,
            "bank_account_id": self.journal.bank_account_id.id,
        })
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": ch_pm.id,
            "journal_id": ch_journal.id,
        })
        payment = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.creditor.id,
            "partner_bank_id": qr_bank.id,
            "amount": 100.0,
            "currency_id": ch_journal.currency_id.id,
            "journal_id": ch_journal.id,
            "payment_method_line_id": line.id,
            "date": date.today(),
            "memo": "000000000000000000000000123",
        })
        xml_bytes = ch_journal.create_iso20022_credit_transfer(
            payment, "iso20022_ch")
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        # NURG service level (CHF payments are never forced to SEPA) and
        # the journal charge bearer.
        svc = root.find(".//d:PmtInf/d:PmtTpInf/d:SvcLvl/d:Cd", ns)
        self.assertIsNotNone(svc)
        self.assertEqual(svc.text, "NURG")
        self.assertEqual(root.find(".//d:PmtInf/d:ChrgBr", ns).text, "SHAR")
        # 27-char zero-padded QRR structured reference.
        strd = root.find(".//d:CdtTrfTxInf/d:RmtInf/d:Strd", ns)
        self.assertIsNotNone(strd)
        prtry = strd.find("d:CdtrRefInf/d:Tp/d:CdOrPrtry/d:Prtry", ns)
        self.assertIsNotNone(prtry)
        self.assertEqual(prtry.text, "QRR")
        ref = strd.find("d:CdtrRefInf/d:Ref", ns).text
        self.assertEqual(len(ref), 27)
        self.assertTrue(ref.isdigit())
        self.assertEqual(ref, "000000000000000000000000123")
        # The Swiss debtor is identified by its account only: no <Id>.
        self.assertIsNone(root.find(".//d:Dbtr/d:Id", ns))
        ch_journal.validate_iso20022_xml(xml_bytes, "iso20022_ch")

    def test_swedish_iso20022_se(self):
        # A5: Swedish flavour — BANK/CUST OrgId scheme, identification-only
        # <InitgPty> and a mandatory OrgId.
        se_pm = self.env.ref("account_iso20022.account_payment_method_iso20022_se")
        line = self.env["account.payment.method.line"].create({
            "payment_method_id": se_pm.id,
            "journal_id": self.journal.id,
        })
        line.invalidate_recordset()
        self.assertEqual(line.sepa_pain_version, "pain.001.001.09")
        payment = self._create_payment(line)
        xml_bytes = self.journal.create_iso20022_credit_transfer(
            payment, "iso20022_se")
        root = etree.fromstring(xml_bytes)
        ns = {"d": NS_09}
        initg = root.find(".//d:GrpHdr/d:InitgPty", ns)
        self.assertIsNotNone(initg)
        # Identification only: no <Nm> for the Swedish profile.
        self.assertIsNone(initg.find("d:Nm", ns))
        othr = initg.find("d:Id/d:OrgId/d:Othr", ns)
        self.assertIsNotNone(othr)
        self.assertEqual(othr.find("d:Id", ns).text, "0123456789")
        # The company partner owns a BIC bank account -> BANK scheme.
        self.assertEqual(othr.find("d:SchmeNm/d:Cd", ns).text, "BANK")
        self.journal.validate_iso20022_xml(xml_bytes, "iso20022_se")

        # A company without any BIC bank account reports the CUST scheme.
        self.company.partner_id.bank_ids.write({"bank_bic": False})
        payment_b = self._create_payment(line)
        xml_bytes_b = self.journal.create_iso20022_credit_transfer(
            payment_b, "iso20022_se")
        root_b = etree.fromstring(xml_bytes_b)
        othr_b = root_b.find(
            ".//d:GrpHdr/d:InitgPty/d:Id/d:OrgId/d:Othr", ns)
        self.assertIsNotNone(othr_b)
        self.assertEqual(othr_b.find("d:Id", ns).text, "0123456789")
        self.assertEqual(othr_b.find("d:SchmeNm/d:Cd", ns).text, "CUST")
        self.journal.validate_iso20022_xml(xml_bytes_b, "iso20022_se")

        # The OrgId is required: validation must refuse the batch.
        batch2 = self.env["account.batch.payment"].create({
            "batch_type": "outbound",
            "journal_id": self.journal.id,
            "payment_ids": [(6, 0, payment_b.ids)],
        })
        self.company.iso20022_orgid_id = False
        batch2.invalidate_recordset()
        with self.assertRaises(UserError):
            batch2.validate_batch()
        self.company.iso20022_orgid_id = "0123456789"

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
        # A5: the U.S. flavour always uses the pain.001.001.03 namespace.
        ns = {"d": NS_03}
        self.assertTrue(root.nsmap[None].endswith("pain.001.001.03"))
        # ABA clearing system member identification on the creditor agent.
        fin = root.find(".//d:CdtTrfTxInf/d:CdtrAgt/d:FinInstnId", ns)
        self.assertIsNotNone(fin)
        mmbid = fin.find("d:ClrSysMmbId/d:MmbId", ns)
        self.assertIsNotNone(mmbid)
        self.assertEqual(mmbid.text, "021000021")
        sysid = fin.find("d:ClrSysMmbId/d:ClrSysId/d:Cd", ns)
        self.assertIsNotNone(sysid)
        self.assertEqual(sysid.text, "USABA")
        # CCD local instrument for U.S. corporate credit transfers.
        lcl = root.find(".//d:PmtInf/d:PmtTpInf/d:LclInstrm/d:Cd", ns)
        self.assertIsNotNone(lcl)
        self.assertEqual(lcl.text, "CCD")
        # CHID debtor identification scheme.
        schme = root.find(
            ".//d:Dbtr/d:Id/d:OrgId/d:Othr/d:SchmeNm/d:Cd", ns)
        self.assertIsNotNone(schme)
        self.assertEqual(schme.text, "CHID")
        # No structured address elements in the .03 flavour.
        self.assertFalse(root.findall(".//d:StrtNm", ns))
        # <InstrId> is stripped of the U.S. disallowed characters.
        instr = root.find(".//d:CdtTrfTxInf/d:PmtId/d:InstrId", ns)
        if instr is not None and instr.text:
            self.assertNotRegex(instr.text, r"[*+:'~]")
        us_journal.validate_iso20022_xml(xml_bytes, "iso20022_us")
        # Unit check of the U.S. InstrId sanitization.
        self.assertEqual(sanitize_us_instr_id("INV*+2026:001~'"), "INV2026001")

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

    def test_invalid_bic_lengths_rejected(self):
        # A7: a 6-char BIC is rejected (8 or 11 chars only).
        with self.assertRaises(UserError):
            self.journal._get_cleaned_bic_code("GKCCBE")
        with self.assertRaises(ValueError):
            validate_bic_format("GKCCBE")
        with self.assertRaises(ValueError):
            validate_bic_format("GKCCBEB")
        self.assertEqual(self.journal._get_cleaned_bic_code("GKCCBEBB"),
                         "GKCCBEBB")
        self.assertEqual(self.journal._get_cleaned_bic_code("GKCCBEBBXXX"),
                         "GKCCBEBB")
        # Batch-level BIC validation rejects the 6-char code too.
        bad_bank = self.env["res.partner.bank"].new({"bank_bic": "AGFRFR"})
        with self.assertRaises(UserError):
            self.env["account.batch.payment"]._validate_batch_bic(bad_bank)

    def test_check_payments_for_errors_missing_bank(self):
        # A7: a missing recipient bank account is a blocking finding.
        payment = self._create_payment(self.sepa_ct_method_line,
                                       partner_bank_id=False)
        payment.partner_bank_id = False
        batch = self._create_batch(payment)
        findings = batch.check_payments_for_errors()
        self.assertTrue(findings)
        titles = [finding.get("title", "") for finding in findings]
        self.assertTrue(
            any("recipient bank account" in title for title in titles),
            f"missing recipient bank account not reported: {titles}",
        )
        records = self.env["account.payment"]
        for finding in findings:
            if "recipient bank account" in finding.get("title", ""):
                records |= finding.get("records")
        self.assertIn(payment, records)

    def test_sepa_requires_valid_debtor_iban(self):
        # A7: the debtor IBAN check reads batch.journal_id.bank_account_id.
        payment = self._create_payment(self.sepa_ct_method_line)
        batch = self._create_batch(payment)
        self.journal.bank_account_id.account_number = "NOTANIBAN"
        with self.assertRaises(UserError):
            batch.validate_batch()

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
        # A7: the action returns a valid window action without crashing.
        action = self.journal.action_sepa_ct_to_send()
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "account.payment")
        self.assertTrue(action.get("domain"))

    def test_action_invalid_partners_from_sct(self):
        # A7: the alert button returns a valid window action.
        incomplete = self.env["res.partner"].create({"name": "No Address"})
        payment = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": incomplete.id,
            "amount": 10.0,
            "currency_id": self.journal.currency_id.id or self.company.currency_id.id,
            "journal_id": self.journal.id,
            "payment_method_line_id": self.sepa_ct_method_line.id,
            "partner_bank_id": self.creditor_bank.id,
            "date": date.today(),
        })
        batch = self._create_batch(payment)
        self.assertIn(incomplete, batch.invalid_sct_partners_ids)
        action = batch.action_invalid_partners_from_sct()
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "res.partner")
        self.assertIn(incomplete.id, action["domain"][0][2])

    def test_dashboard_data_batched_counts_sepa_ct(self):
        # F2: the dashboard hook runs with zero arguments and counts the
        # paid/unsent/unmatched outbound sepa_ct payments.
        payment = self._create_payment(self.sepa_ct_method_line)
        payment.write({"state": "paid", "is_sent": False, "is_matched": False})
        data = self.journal._get_journal_dashboard_data_batched()
        self.assertIsInstance(data, dict)
        entry = data.get(self.journal.id)
        self.assertIsInstance(entry, dict)
        self.assertIn("num_sepa_ct_to_send", entry)
        self.assertGreaterEqual(entry["num_sepa_ct_to_send"], 1)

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