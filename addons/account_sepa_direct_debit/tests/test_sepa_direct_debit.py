# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from dateutil.relativedelta import relativedelta
from lxml import etree
from odoo import fields
from odoo.addons.account_sepa_direct_debit.models.sepa_utils import (
    sanitize_sepa_text,
    validate_creditor_identifier,
)
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


def _compute_creditor_id(country, business_code, national):
    reordered = f"{national.upper()}{country.upper()}00"
    digits = "".join(str(ord(c) - 55) if c.isalpha() else c for c in reordered)
    chk = 98 - (int(digits) % 97)
    return f"{country.upper()}{chk:02d}{business_code}{national}"


@tagged("post_install", "-at_install")
class TestSepaDirectDebit(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True
        cls.belgium = cls.env.ref("base.be")
        cls.france = cls.env.ref("base.fr")
        cls.creditor_id = _compute_creditor_id("BE", "ZZZ", "0419283746")

        cls.company = cls.env["res.company"].create(
            {
                "name": "EuroTest Holdings BV",
                "currency_id": cls.eur.id,
                "country_id": cls.belgium.id,
                "street": "Avenue Louise 240",
                "zip": "1050",
                "city": "Brussels",
                "sdd_creditor_identifier": cls.creditor_id,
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
                "bank_name": "BNP Paribas Fortis",
                "bank_bic": "GEBABEBB",
                "company_id": cls.company.id,
            }
        )
        cls.sdd_journal = (
            cls.env["account.journal"]
            .with_company(cls.company)
            .create(
                {
                    "name": "SEPA Main Bank",
                    "type": "bank",
                    "code": "SPBK",
                    "company_id": cls.company.id,
                    "currency_id": cls.eur.id,
                    "bank_account_id": cls.comp_bank.id,
                    "debit_sepa_pain_version": "pain.008.001.08",
                }
            )
        )
        sdd_pm = cls.env.ref("account_sepa_direct_debit.payment_method_sdd")
        cls.sdd_method_line = cls.sdd_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "sdd"
        )[:1]
        if not cls.sdd_method_line:
            cls.sdd_method_line = cls.env["account.payment.method.line"].create(
                {
                    "name": "SEPA Direct Debit",
                    "payment_method_id": sdd_pm.id,
                    "journal_id": cls.sdd_journal.id,
                }
            )

        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Atelier Café Müller & Co NV",
                "vat": "BE0477472701",
                "street": "Meir 48",
                "zip": "2000",
                "city": "Antwerp",
                "country_id": cls.belgium.id,
                "email": "billing@vermeer.example",
            }
        )
        cls.cust_bank = cls.env["res.partner.bank"].create(
            {
                "account_number": "BE43068999999501",
                "partner_id": cls.customer.id,
                "bank_name": "Belfius",
                "bank_bic": "GKCCBEBB",
                "allow_out_payment": True,
            }
        )
        cls.individual = cls.env["res.partner"].create(
            {
                "name": "Clara Koster",
                "is_company": False,
                "street": "12 Rue de Rivoli",
                "zip": "75001",
                "city": "Paris",
                "country_id": cls.france.id,
                "email": "clara@example.com",
            }
        )
        cls.ind_bank = cls.env["res.partner.bank"].create(
            {
                "account_number": "FR7630006000011234567890189",
                "partner_id": cls.individual.id,
                "allow_out_payment": True,
            }
        )

    def _create_active_mandate(
        self, partner=None, bank=None, scheme="CORE", one_off=False, start_date=None
    ):
        m = (
            self.env["account.direct.debit.mandate"]
            .with_company(self.company)
            .create(
                {
                    "partner_id": (partner or self.customer).id,
                    "partner_bank_id": (bank or self.cust_bank).id,
                    "company_id": self.company.id,
                    "mandate_type": "sepa",
                    "sdd_scheme": scheme,
                    "one_off": one_off,
                    "start_date": start_date or fields.Date.context_today(self),
                    "pre_notification_period": 2,
                }
            )
        )
        m.action_validate_mandate()
        return m

    def _create_sdd_payment(self, mandate, amount, memo="INV/TEST"):
        pay = (
            self.env["account.payment"]
            .with_company(self.company)
            .create(
                {
                    "payment_type": "inbound",
                    "partner_type": "customer",
                    "partner_id": mandate.partner_id.id,
                    "amount": amount,
                    "currency_id": self.eur.id,
                    "journal_id": self.sdd_journal.id,
                    "payment_method_line_id": self.sdd_method_line.id,
                    "mandate_id": mandate.id,
                    "memo": memo,
                    "company_id": self.company.id,
                }
            )
        )
        pay.action_post()
        return pay

    def test_01_creditor_identifier_mod97_and_sanitization(self):
        """Scenario A7: EPC AT-02 Mod 97-10 Creditor Identifier & EPC Latin transliteration."""
        self.assertEqual(validate_creditor_identifier(self.creditor_id), self.creditor_id)
        with self.assertRaises(ValidationError):
            self.company.sdd_creditor_identifier = "BE00ZZZ0419283746"  # wrong checksum
        with self.assertRaises(ValidationError):
            self.company.sdd_creditor_identifier = "BE71ZZZ" + "1" * 30  # > 35 chars
        with self.assertRaises(ValidationError):
            self.company.sdd_creditor_identifier = "INVALID"
        # Sanitization transliterates accents, German ß, Greek, Cyrillic, collapses //
        cleaned = sanitize_sepa_text("  /Café Müller // Straße Ωmega Тест/  ", max_bytes=70)
        self.assertEqual(cleaned, "Cafe Muller / Strasse Omega Test")

    def test_02_b2b_non_company_non_iban_one_off_dormancy_and_pdf(self):
        """Scenarios A8, A9, A10: B2B, IBAN, one-off close, 36m dormancy, Send & Print."""
        # B2B on individual rejected
        m_b2b_ind = (
            self.env["account.direct.debit.mandate"]
            .with_company(self.company)
            .create(
                {
                    "partner_id": self.individual.id,
                    "partner_bank_id": self.ind_bank.id,
                    "company_id": self.company.id,
                    "mandate_type": "sepa",
                    "sdd_scheme": "B2B",
                }
            )
        )
        with self.assertRaises(UserError):
            m_b2b_ind.action_validate_mandate()

        # Non-IBAN rejected
        raw_bank = self.env["res.partner.bank"].create(
            {
                "account_number": "1234567890",
                "partner_id": self.customer.id,
                "allow_out_payment": True,
            }
        )
        m_non_iban = (
            self.env["account.direct.debit.mandate"]
            .with_company(self.company)
            .create(
                {
                    "partner_id": self.customer.id,
                    "partner_bank_id": raw_bank.id,
                    "company_id": self.company.id,
                    "mandate_type": "sepa",
                }
            )
        )
        with self.assertRaises(UserError):
            m_non_iban.action_validate_mandate()

        # Send & Print wizard generates PDF attachment, marks sent, emails, returns download URL
        m_send = (
            self.env["account.direct.debit.mandate"]
            .with_company(self.company)
            .create(
                {
                    "partner_id": self.customer.id,
                    "partner_bank_id": self.cust_bank.id,
                    "company_id": self.company.id,
                    "mandate_type": "sepa",
                    "sdd_scheme": "CORE",
                }
            )
        )
        wiz_act = m_send.action_send_and_print()
        wiz = self.env["account.mandate.send.wizard"].browse(wiz_act["res_id"])
        wiz.write({"checkbox_download": True, "checkbox_send_mail": True})
        dl_act = wiz.action_send_and_print()
        self.assertEqual(dl_act["type"], "ir.actions.act_url")
        self.assertTrue(m_send.is_sent)
        self.assertTrue(m_send.message_main_attachment_id)
        self.assertTrue(m_send.mandate_pdf_file)

        # One-off mandate auto-closes when payment posts (transitions to paid)
        m_one = self._create_active_mandate(one_off=True)
        self._create_sdd_payment(m_one, 120.0, memo="ONE-OFF")
        self.assertEqual(m_one.state, "closed")
        self.assertEqual(m_one.end_date, fields.Date.context_today(self))

        # 36-month dormancy expiry
        old_start = fields.Date.context_today(self) - relativedelta(months=37)
        m_dormant = self._create_active_mandate(start_date=old_start)
        self.env["account.direct.debit.mandate"].cron_update_and_remind_expired_mandates()
        self.assertEqual(m_dormant.state, "closed")

    def test_03_pain008_08_and_02_xml_generation_and_prenotif(self):
        """Scenarios A12, A13: pain.008.001.08 structured & pain.008.001.02 legacy XML export."""
        m_core = self._create_active_mandate(scheme="CORE")
        p1 = self._create_sdd_payment(m_core, 2450.0, memo="INV/2026/00001")
        p2 = self._create_sdd_payment(m_core, 1280.0, memo="INV/2026/00002")

        self.assertGreaterEqual(self.sdd_journal.sdd_payments_to_send_number, 2)
        coll_date = fields.Date.context_today(self) + timedelta(days=7)
        batch = (
            self.env["account.batch.payment"]
            .with_company(self.company)
            .create(
                {
                    "journal_id": self.sdd_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.sdd_method_line.payment_method_id.id,
                    "sdd_required_collection_date": coll_date,
                    "sdd_batch_booking": True,
                    "payment_ids": [(6, 0, [p1.id, p2.id])],
                }
            )
        )
        batch.validate_batch()
        self.assertEqual(batch.state, "sent")
        self.assertTrue(batch.export_filename.startswith("PAIN008"))
        self.assertTrue(batch.export_filename.endswith(".xml"))

        raw_obj = batch.export_file_attachment_id.raw
        if isinstance(raw_obj, (bytes, bytearray)):
            xml_bytes = bytes(raw_obj)
        elif hasattr(raw_obj, "read"):
            xml_bytes = raw_obj.read()
        else:
            xml_bytes = bytes(raw_obj)
        self.assertTrue(xml_bytes.startswith(b"<?xml"))
        self.assertTrue(batch.export_file)
        doc = etree.fromstring(xml_bytes)
        ns08 = {"p": "urn:iso:std:iso:20022:tech:xsd:pain.008.001.08"}
        self.assertEqual(doc.xpath("string(//p:GrpHdr/p:NbOfTxs)", namespaces=ns08), "2")
        self.assertEqual(doc.xpath("string(//p:GrpHdr/p:CtrlSum)", namespaces=ns08), "3730.00")
        self.assertEqual(doc.xpath("string(//p:PmtInf/p:PmtMtd)", namespaces=ns08), "DD")
        self.assertEqual(doc.xpath("string(//p:PmtInf/p:BtchBookg)", namespaces=ns08), "true")
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:PmtTpInf/p:SvcLvl/p:Cd)", namespaces=ns08), "SEPA"
        )
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:PmtTpInf/p:LclInstrm/p:Cd)", namespaces=ns08), "CORE"
        )
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:PmtTpInf/p:SeqTp)", namespaces=ns08), "RCUR"
        )
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:Cdtr/p:PstlAdr/p:TwnNm)", namespaces=ns08), "Brussels"
        )
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:Cdtr/p:PstlAdr/p:Ctry)", namespaces=ns08), "BE"
        )
        self.assertEqual(
            doc.xpath("string(//p:PmtInf/p:CdtrAgt/p:FinInstnId/p:BICFI)", namespaces=ns08),
            "GEBABEBB",
        )
        self.assertEqual(
            doc.xpath(
                "string(//p:PmtInf/p:CdtrSchmeId/p:Id/p:PrvtId/p:Othr/p:Id)", namespaces=ns08
            ),
            self.creditor_id,
        )
        dbtr_nm = doc.xpath("string(//p:DrctDbtTxInf[1]/p:Dbtr/p:Nm)", namespaces=ns08)
        self.assertEqual(dbtr_nm, "Atelier Cafe Muller + Co NV")
        self.assertEqual(
            doc.xpath("string(//p:DrctDbtTxInf[1]/p:Dbtr/p:PstlAdr/p:TwnNm)", namespaces=ns08),
            "Antwerp",
        )
        self.assertEqual(
            doc.xpath(
                "string(//p:DrctDbtTxInf[1]/p:DbtrAgt/p:FinInstnId/p:BICFI)", namespaces=ns08
            ),
            "GKCCBEBB",
        )

        # Customer pre-notification email posted on payment with masked IBAN last 4
        bodies = " ".join(str(m.body or "") for m in p1.message_ids)
        self.assertIn("9501", bodies)
        self.assertIn(m_core.name, bodies)

        # Block deletion of sent batch
        with self.assertRaises(UserError):
            batch.unlink()

        # Missing City fails in pain.008.001.08
        no_city = self.env["res.partner"].create(
            {"name": "No City BV", "is_company": True, "country_id": self.belgium.id}
        )
        nc_bank = self.env["res.partner.bank"].create(
            {
                "account_number": "BE71096123456769",
                "partner_id": no_city.id,
                "allow_out_payment": True,
            }
        )
        m_nc = self._create_active_mandate(partner=no_city, bank=nc_bank)
        p_nc = self._create_sdd_payment(m_nc, 50.0)
        with self.assertRaises(UserError):
            p_nc.generate_xml(self.company, coll_date, version="pain.008.001.08")

        # Switch to pain.008.001.02 legacy XML
        self.sdd_journal.debit_sepa_pain_version = "pain.008.001.02"
        p3 = self._create_sdd_payment(m_core, 300.0, memo="LEGACY")
        xml02 = p3.generate_xml(self.company, coll_date)
        doc02 = etree.fromstring(xml02)
        ns02 = {"p": "urn:iso:std:iso:20022:tech:xsd:pain.008.001.02"}
        self.assertEqual(
            doc02.xpath("string(//p:PmtInf/p:CdtrAgt/p:FinInstnId/p:BIC)", namespaces=ns02),
            "GEBABEBB",
        )
        self.assertTrue(doc02.xpath("//p:DrctDbtTxInf/p:Dbtr/p:PstlAdr/p:AdrLine", namespaces=ns02))
        self.sdd_journal.debit_sepa_pain_version = "pain.008.001.08"

    def test_04_mixed_schemes_early_date_revoked_and_5day_warning(self):
        """Scenario A14: Mixed schemes, <2d date, revoked mandate, 5-day notice warning."""
        m_core = self._create_active_mandate(scheme="CORE")
        m_b2b = self._create_active_mandate(scheme="B2B")
        p_core = self._create_sdd_payment(m_core, 100.0)
        p_b2b = self._create_sdd_payment(m_b2b, 200.0)
        today = fields.Date.context_today(self)

        # Mixed schemes blocked
        with self.assertRaises(ValidationError):
            self.env["account.batch.payment"].with_company(self.company).create(
                {
                    "journal_id": self.sdd_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.sdd_method_line.payment_method_id.id,
                    "sdd_required_collection_date": today + timedelta(days=6),
                    "payment_ids": [(6, 0, [p_core.id, p_b2b.id])],
                }
            )

        # < 2 days blocked
        with self.assertRaises(ValidationError):
            self.env["account.batch.payment"].with_company(self.company).create(
                {
                    "journal_id": self.sdd_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.sdd_method_line.payment_method_id.id,
                    "sdd_required_collection_date": today + timedelta(days=1),
                    "payment_ids": [(6, 0, [p_core.id])],
                }
            )

        # 2..4 days on first-time mandate permitted with warning banner
        b_warn = (
            self.env["account.batch.payment"]
            .with_company(self.company)
            .create(
                {
                    "journal_id": self.sdd_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.sdd_method_line.payment_method_id.id,
                    "sdd_required_collection_date": today + timedelta(days=3),
                    "payment_ids": [(6, 0, [p_b2b.id])],
                }
            )
        )
        self.assertTrue(b_warn.sdd_show_first_time_warning)
        self.assertIn(p_b2b, b_warn.sdd_first_time_payment_ids)

        # Revoked mandate blocks batch validation
        m_core.action_revoke_mandate()
        b_rev = (
            self.env["account.batch.payment"]
            .with_company(self.company)
            .create(
                {
                    "journal_id": self.sdd_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.sdd_method_line.payment_method_id.id,
                    "sdd_required_collection_date": today + timedelta(days=6),
                    "payment_ids": [(6, 0, [p_core.id])],
                }
            )
        )
        with self.assertRaises(UserError):
            b_rev.validate_batch()
