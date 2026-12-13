# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import os
import re
import uuid
from datetime import datetime

from lxml import etree
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .account_payment_method import ISO20022_CODES
from .iso20022_text import (
    clean_bic,
    epc_sanitize_text,
    is_swiss_qr_iban,
    normalize_iban,
)

PAIN_001_NS = {
    "pain.001.001.03": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03",
    "pain.001.001.09": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09",
}


def _iso_date(value):
    return value.strftime("%Y-%m-%d") if value else ""


class AccountJournal(models.Model):
    _inherit = "account.journal"

    has_sepa_ct_payment_method = fields.Boolean(
        compute="_compute_has_iso20022_payment_methods",
    )
    has_iso20022_payment_method = fields.Boolean(
        compute="_compute_has_iso20022_payment_methods",
    )
    iso20022_default_priority = fields.Selection(
        selection=[
            ("NORM", "Normal"),
            ("HIGH", "High"),
            ("URGP", "Urgent"),
            ("SVDA", "Very urgent"),
        ],
        required=True,
        default="NORM",
        string="Default ISO20022 Priority",
    )
    iso20022_charge_bearer = fields.Selection(
        selection=[
            ("SLEV", "Following service level"),
            ("SHAR", "Shared"),
            ("DEBT", "Borrower"),
            ("CRED", "Lender"),
        ],
        default="SHAR",
        string="Default ISO20022 Charge Bearer",
    )

    @api.depends("outbound_payment_method_line_ids.code")
    def _compute_has_iso20022_payment_methods(self):
        ch_force = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_str("iso20022_ch_force_sepa")
        )
        for journal in self:
            codes = journal.outbound_payment_method_line_ids.mapped("code")
            journal.has_sepa_ct_payment_method = (
                "sepa_ct" in codes
                or (bool(ch_force) and "iso20022_ch" in codes)
            )
            journal.has_iso20022_payment_method = any(
                code in ISO20022_CODES for code in codes
            )

    def _default_outbound_payment_methods(self):
        res = super()._default_outbound_payment_methods()
        empty = self.env["account.payment.method"]
        if self._is_payment_method_available("sepa_ct"):
            sepa = self.env.ref(
                "account_iso20022.account_payment_method_sepa_ct", raise_if_not_found=False
            )
            res |= sepa or empty
        else:
            for code, xmlid in (
                ("iso20022_se", "account_iso20022.account_payment_method_iso20022_se"),
                ("iso20022_ch", "account_iso20022.account_payment_method_iso20022_ch"),
                ("iso20022_us", "account_iso20022.account_payment_method_iso20022_us"),
                ("iso20022", "account_iso20022.account_payment_method_iso20022"),
            ):
                if self._is_payment_method_available(code):
                    res |= self.env.ref(xmlid, raise_if_not_found=False) or empty
                    break
        return res

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------
    def _get_journal_dashboard_data_batched(self, journals):
        res = super()._get_journal_dashboard_data_batched(journals)
        Payment = self.env["account.payment"]
        for journal in journals:
            key = None
            for candidate in (journal.id, f"journal_{journal.id}"):
                if candidate in res:
                    key = candidate
                    break
            if key is None:
                continue
            res[key]["num_sepa_ct_to_send"] = Payment.search_count([
                ("journal_id", "=", journal.id),
                ("payment_type", "=", "outbound"),
                ("state", "=", "draft"),
                ("payment_method_line_id.code", "=", "sepa_ct"),
                ("move_id", "!=", False),
            ])
        return res

    def action_sepa_ct_to_send(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "account.action_account_payments"
        )
        domain = [
            ("journal_id", "=", self.id),
            ("payment_type", "=", "outbound"),
            ("state", "=", "draft"),
            ("payment_method_line_id.code", "=", "sepa_ct"),
            ("move_id", "!=", False),
        ]
        if action.get("domain"):
            action["domain"] = list(action["domain"]) + list(domain)
        else:
            action["domain"] = domain
        return action

    # ==================================================================
    # XML generator helpers
    # ==================================================================
    @api.model
    def get_document_namespace(self, payment_method_code, pain_version=None):
        pain_version = pain_version or payment_method_code
        return PAIN_001_NS.get(
            pain_version,
            "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09",
        )

    @api.model
    def _get_schema_location(self, payment_method_code, pain_version=None):
        pain_version = pain_version or payment_method_code
        if str(pain_version).startswith("pain.001.001.03"):
            filename = "pain.001.001.03.xsd"
        else:
            filename = "pain.001.001.09.xsd"
        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "schemas", filename,
        )

    @api.model
    def _should_use_pain_09(self, payment_method_line):
        """Return True when the pain.001.001.09 flavour must be used."""
        code = payment_method_line.code
        if code.startswith("iso20022"):
            return True
        pain_version = payment_method_line.sepa_pain_version or "pain.001.001.09"
        if pain_version == "pain.001.001.03":
            return False
        force_pain_09 = self.env["ir.config_parameter"].sudo().get_str(
            "account_iso20022.force_iso_20022_pain_09",
        )
        if force_pain_09 in ("True", "true", "1"):
            return True
        return pain_version == "pain.001.001.09"

    @api.model
    def _get_CtrlSum(self, group_header, payments, currency):
        total = sum(payments.mapped("amount"))
        etree.SubElement(group_header, "CtrlSum").text = f"{total:.2f}"

    @api.model
    def _get_InitgPty(self, group_header, company):
        InitgPty = etree.SubElement(group_header, "InitgPty")
        name = company.iso20022_initiating_party_name
        if not name:
            name = epc_sanitize_text(company.partner_id.name or company.name, 70)
        etree.SubElement(InitgPty, "Nm").text = (name or "")[:70]

    @api.model
    def _get_PmtTpInf(self, pmt_inf, journal, payments, sct_generic=False):
        PmtTpInf = etree.SubElement(pmt_inf, "PmtTpInf")
        self._get_SvcLvlText(PmtTpInf, journal, payments, sct_generic)
        return PmtTpInf

    @api.model
    def _get_SvcLvlText(self, PmtTpInf, journal, payments, sct_generic=False):
        payment = payments[0]
        code = payment.payment_method_line_id.code
        SvcLvl = etree.SubElement(PmtTpInf, "SvcLvl")
        force_sepa = self.env["ir.config_parameter"].sudo().get_str(
            "iso20022_ch_force_sepa",
        ) in ("True", "true", "1")
        force_sepa_for_eur = self.env["ir.config_parameter"].sudo().get_str(
            "account_iso20022.force_sepa_for_eur",
        ) in ("True", "true", "1")
        if sct_generic or code == "sepa_ct" or (
            force_sepa_for_eur and payment.currency_id.name == "EUR"
        ):
            etree.SubElement(SvcLvl, "Cd").text = "SEPA"
        elif code == "iso20022_se":
            etree.SubElement(SvcLvl, "Prtry").text = "BGNR"
        elif code == "iso20022_ch":
            etree.SubElement(SvcLvl, "Prtry").text = "GTC" if force_sepa else "QRR"
        elif code == "iso20022_us":
            etree.SubElement(SvcLvl, "Prtry").text = "USABA"
        else:
            etree.SubElement(SvcLvl, "Cd").text = "SEPA"

    @api.model
    def _get_CtgyPurp(self, PmtTpInf, journal, payments):
        pass

    @api.model
    def _get_LclInstrm(self, PmtTpInf, journal, payments):
        local_code = self.env["ir.config_parameter"].sudo().get_str(
            "account_iso20022.local_instrument_code",
        )
        if local_code:
            LclInstrm = etree.SubElement(PmtTpInf, "LclInstrm")
            etree.SubElement(LclInstrm, "Prtry").text = local_code

    @api.model
    def _get_ReqdExctnDt_content(self, pmt_inf, journal, payments, pain09):
        ReqdExctnDt = etree.SubElement(pmt_inf, "ReqdExctnDt")
        date = (payments[0].date if payments else False) or fields.Date.context_today(self)
        if pain09:
            # pain.001.001.09 wraps the date in a <Dt><Dt> structure.
            Dt = etree.SubElement(ReqdExctnDt, "Dt")
            etree.SubElement(Dt, "Dt").text = _iso_date(date)
        else:
            ReqdExctnDt.text = _iso_date(date)

    @api.model
    def _get_Dbtr(self, pmt_inf, journal, payments, pain09):
        Dbtr = etree.SubElement(pmt_inf, "Dbtr")
        company = journal.company_id
        partner = company.partner_id
        etree.SubElement(Dbtr, "Nm").text = epc_sanitize_text(
            partner.name or company.name, 70
        )
        Id = etree.SubElement(Dbtr, "Id")
        if pain09 and company.iso20022_lei:
            etree.SubElement(Id, "LEI").text = company.iso20022_lei
        if company.iso20022_orgid_id:
            OrgId = etree.SubElement(Id, "OrgId")
            Othr = etree.SubElement(OrgId, "Othr")
            etree.SubElement(Othr, "Id").text = company.iso20022_orgid_id
            if company.iso20022_orgid_issr:
                etree.SubElement(Othr, "Issr").text = company.iso20022_orgid_issr
        self._get_PstlAdr(Dbtr, partner)
        return Dbtr

    @api.model
    def _get_DbtrAcct(self, Dbtr, journal, payments, pain09):
        # DbtrAcct is a PmtInf level element, sibling of Dbtr.
        DbtrAcct = etree.SubElement(Dbtr.getparent(), "DbtrAcct")
        self._get_DbtrAcctOthr(DbtrAcct, journal.bank_account_id, pain09)

    @api.model
    def _get_DbtrAcctOthr(self, DbtrAcct, bank_account, pain09):
        IBAN = etree.SubElement(DbtrAcct, "IBAN")
        IBAN.text = normalize_iban(bank_account.account_number)

    @api.model
    def _get_ChrgBr(self, pmt_inf, payments):
        bearer = payments[0].iso20022_charge_bearer or "SLEV"
        etree.SubElement(pmt_inf, "ChrgBr").text = bearer

    @api.model
    def _get_CdtTrfTxInf(self, pmt_inf, payment, journal, pain09,
                         sct_generic=False):
        """Append the transaction level elements of a payment."""
        if pain09:
            UETR = etree.SubElement(pmt_inf, "UETR")
            uetr = payment.iso20022_uetr or payment.transaction_uuid
            if not uetr or len(uetr.replace("-", "")) != 32:
                uetr = str(uuid.uuid4())
                payment.write({"iso20022_uetr": uetr})
            UETR.text = uetr
        bank_account = payment.partner_bank_id
        if not self._skip_CdtrAgt(bank_account, pain09):
            CdtrAgt = etree.SubElement(pmt_inf, "CdtrAgt")
            FinInstnId = self._get_FinInstnId(CdtrAgt, bank_account, pain09)
            self._get_ClrSysMmbId(
                FinInstnId, bank_account, payment.payment_method_line_id.code
            )
        Cdtr = etree.SubElement(pmt_inf, "Cdtr")
        creditor_partner = payment.partner_id.commercial_partner_id
        etree.SubElement(Cdtr, "Nm").text = epc_sanitize_text(
            creditor_partner.name, 70
        )
        self._get_PstlAdr(Cdtr, creditor_partner)
        CdtrAcct = etree.SubElement(pmt_inf, "CdtrAcct")
        self._get_CdtrAcct(CdtrAcct, bank_account, pain09)
        # Structured remittance (Belgian / SCOR third party beneficiary).
        strd = self.get_strd_tree(payment)
        if strd is not False:
            RmtInf = etree.SubElement(pmt_inf, "RmtInf")
            RmtInf.append(strd)
        else:
            self._get_RmtInf(pmt_inf, payment)
        return pmt_inf

    @api.model
    def _get_CdtrAgt(self, pmt_inf, bank_account, pain09):
        CdtrAgt = etree.SubElement(pmt_inf, "CdtrAgt")
        self._get_FinInstnId(CdtrAgt, bank_account, pain09)
        return CdtrAgt

    @api.model
    def _skip_CdtrAgt(self, bank_account, pain09):
        """pain.001.001.09 allows omitting CdtrAgt when no BIC is known."""
        return pain09 and not (bank_account.bank_bic or "").strip()

    @api.model
    def _get_FinInstnId(self, parent, bank_account, pain09):
        FinInstnId = etree.SubElement(parent, "FinInstnId")
        bic = self._get_cleaned_bic_code(bank_account.bank_bic)
        if bic:
            etree.SubElement(FinInstnId, self._get_bic_tag(pain09)).text = bic
        return FinInstnId

    @api.model
    def _get_ClrSysMmbId(self, parent, bank_account, payment_method_code):
        clearing = bank_account.clearing_number or ""
        if not clearing:
            return
        if payment_method_code == "iso20022_us":
            ClrSysMmbId = etree.SubElement(parent, "ClrSysMmbId")
            etree.SubElement(ClrSysMmbId, "ClrSysId").text = "USABA"
            etree.SubElement(ClrSysMmbId, "MmbId").text = clearing
        elif payment_method_code == "iso20022_se":
            ClrSysMmbId = etree.SubElement(parent, "ClrSysMmbId")
            Prtry = etree.SubElement(ClrSysMmbId, "Prtry")
            etree.SubElement(Prtry, "Cd").text = "BGNR"
            etree.SubElement(Prtry, "Id").text = clearing
        elif payment_method_code == "iso20022_ch":
            ClrSysMmbId = etree.SubElement(parent, "ClrSysMmbId")
            Prtry = etree.SubElement(ClrSysMmbId, "Prtry")
            etree.SubElement(Prtry, "Cd").text = "ISO"
            etree.SubElement(Prtry, "Id").text = clearing

    @api.model
    def _get_CdtrAcct(self, CdtrAcct, bank_account, pain09):
        self._get_CdtrAcctIdOthr(CdtrAcct, bank_account, pain09)

    @api.model
    def _get_CdtrAcctIdOthr(self, CdtrAcct, bank_account, pain09):
        IBAN = etree.SubElement(CdtrAcct, "IBAN")
        IBAN.text = normalize_iban(bank_account.account_number)

    @api.model
    def _get_RmtInf(self, pmt_inf, payment):
        RmtInf = etree.SubElement(pmt_inf, "RmtInf")
        self._get_RmtInf_content(RmtInf, payment)

    @api.model
    def _get_RmtInf_content(self, RmtInf, payment):
        ref = payment.memo or payment.name or ""
        etree.SubElement(RmtInf, "Ustrd").text = \
            epc_sanitize_text(ref, 140)[:140]

    @api.model
    def get_strd_tree(self, payment):
        """Return a structured remittance <Strd> tree or False.

        Used for Belgian third party beneficiary payments.
        """
        bank_account = payment.partner_bank_id
        if (not bank_account.is_third_party
                or not bank_account.third_party_beneficiary_id):
            return False
        Strd = etree.Element("Strd")
        RfrdDocInf = etree.SubElement(Strd, "RfrdDocInf")
        Tp = etree.SubElement(RfrdDocInf, "Tp")
        etree.SubElement(Tp, "Prtry").text = "SCOR"
        RmtInf = etree.SubElement(Strd, "RmtInf")
        beneficiary = bank_account.third_party_beneficiary_id
        etree.SubElement(RmtInf, "Ustrd").text = epc_sanitize_text(
            "Third party beneficiary: %s" % (beneficiary.name or ""), 140
        )[:140]
        return Strd

    @api.model
    def _get_PstlAdr(self, parent, partner):
        PstlAdr = etree.SubElement(parent, "PstlAdr")
        self.get_postal_address(PstlAdr, partner)
        return PstlAdr

    @api.model
    def get_postal_address(self, PstlAdr, partner):
        if partner.country_id:
            etree.SubElement(PstlAdr, "Ctry").text = partner.country_id.code
        if partner.zip:
            etree.SubElement(PstlAdr, "PstCd").text = partner.zip[:35]
        if partner.city:
            etree.SubElement(PstlAdr, "TwnNm").text = epc_sanitize_text(
                partner.city, 35
            )
        if partner.street:
            etree.SubElement(PstlAdr, "StrtNm").text = epc_sanitize_text(
                partner.street, 70
            )
            etree.SubElement(PstlAdr, "AdrLine").text = epc_sanitize_text(
                partner.street, 70
            )

    @api.model
    def _get_cleaned_bic_code(self, bic):
        return clean_bic(bic)

    @api.model
    def _get_regex_for_bic_code(self):
        return re.compile(r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$")

    @api.model
    def _get_bic_tag(self, pain09):
        return "BICFI" if pain09 else "BIC"

    @api.model
    def _is_qr_iban(self, iban):
        return is_swiss_qr_iban(iban)

    @api.model
    def _is_bank_account_qr_iban(self, bank_account):
        return is_swiss_qr_iban(bank_account.account_number or "")

    # ==================================================================
    # Entry points
    # ==================================================================
    @api.model
    def create_iso20022_credit_transfer(
        self, payments, payment_method_code, batch_booking=False,
        sct_generic=False,
    ):
        """Return the UTF-8 encoded pain.001 XML bytes."""
        document = self.create_iso20022_credit_transfer_content(
            payments, payment_method_code, batch_booking=batch_booking,
            sct_generic=sct_generic,
        )
        return etree.tostring(
            document, encoding="UTF-8", xml_declaration=True, pretty_print=True,
        )

    @api.model
    def create_iso20022_credit_transfer_content(
        self, payments, payment_method_code, batch_booking=False,
        sct_generic=False,
    ):
        """Return the pain.001 Document as an lxml etree.Element."""
        payments = payments.sorted("date")
        if not payments:
            raise UserError(_("No payments to export."))
        journal = payments[0].journal_id
        company = journal.company_id
        payment_method_line = payments[0].payment_method_line_id
        pain09 = self._should_use_pain_09(payment_method_line)
        pain_version = "pain.001.001.09" if pain09 else "pain.001.001.03"
        namespace = self.get_document_namespace(payment_method_code, pain_version)

        Document = etree.Element("Document", nsmap={None: namespace})
        CstmrCdtTrfInitn = etree.SubElement(Document, "CstmrCdtTrfInitn")

        # ---------------- Group header ----------------
        GrpHdr = etree.SubElement(CstmrCdtTrfInitn, "GrpHdr")
        etree.SubElement(GrpHdr, "MsgId").text = str(uuid.uuid4())
        etree.SubElement(GrpHdr, "CreDtTm").text = datetime.utcnow().strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        etree.SubElement(GrpHdr, "NbOfTxs").text = str(len(payments))
        self._get_CtrlSum(GrpHdr, payments, payments[0].currency_id)
        if batch_booking:
            etree.SubElement(GrpHdr, "BtchBookg").text = "true"
        self._get_InitgPty(GrpHdr, company)

        # ---------------- Payment information ----------------
        for payment in payments:
            PmtInf = etree.SubElement(CstmrCdtTrfInitn, "PmtInf")
            etree.SubElement(PmtInf, "PmtInfId").text = \
                "PMT-%s" % (payment.name or payment.id)
            PmtTpInf = self._get_PmtTpInf(PmtInf, journal, payments, sct_generic)
            self._get_LclInstrm(PmtTpInf, journal, payments)
            self._get_ReqdExctnDt_content(PmtInf, journal, payments, pain09)
            Dbtr = self._get_Dbtr(PmtInf, journal, payments, pain09)
            self._get_DbtrAcct(Dbtr, journal, payments, pain09)
            self._get_ChrgBr(PmtInf, payments)
            self._get_CdtTrfTxInf(
                PmtInf, payment, journal, pain09, sct_generic=sct_generic,
            )
        return Document

    @api.model
    def validate_iso20022_xml(self, xml_bytes, payment_method_code,
                              pain_version=None):
        """Validate generated XML bytes against the bundled XSD schema."""
        schema_location = self._get_schema_location(
            payment_method_code, pain_version
        )
        with open(schema_location, "rb") as schema_file:
            xml_schema = etree.XMLSchema(etree.parse(schema_file))
        document = etree.fromstring(xml_bytes)
        xml_schema.assertValid(document)
        return True