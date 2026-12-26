# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import os
import re
import uuid
from datetime import date

from lxml import etree
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .account_payment_method import ISO20022_CODES
from .iso20022_text import (
    clean_bic,
    detect_structured_reference,
    epc_sanitize_text,
    is_swiss_qr_iban,
    normalize_iban,
    sanitize_us_instr_id,
    sanitize_ustrd,
    split_street_and_number,
    validate_bic_format,
)

PAIN_001_NS = {
    "pain.001.001.03": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03",
    "pain.001.001.09": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09",
}

# Only the first available method of this ordered tuple is added to the
# journal default outbound payment methods: the co-installed
# account_payment_mode module returns every outbound method at once.
ISO20022_METHOD_ORDER = (
    "sepa_ct",
    "iso20022_se",
    "iso20022_ch",
    "iso20022_us",
    "iso20022",
)

METHOD_XMLIDS = dict(
    sepa_ct="account_iso20022.account_payment_method_sepa_ct",
    iso20022_se="account_iso20022.account_payment_method_iso20022_se",
    iso20022_ch="account_iso20022.account_payment_method_iso20022_ch",
    iso20022_us="account_iso20022.account_payment_method_iso20022_us",
    iso20022="account_iso20022.account_payment_method_iso20022",
)

UUID4_RE = re.compile(
    r"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"
)
IBAN_RE = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{1,30}$")


def _iso_date(value: date | str | None) -> str:
    return value.strftime("%Y-%m-%d") if value else ""


def _is_uuid4(value: str | None) -> bool:
    return bool(value) and bool(UUID4_RE.match(value or ""))


class CompleteIso20022Journal(models.Model):
    _inherit = "account.journal"

    has_sepa_ct_payment_method = fields.Boolean(
        compute="_compute_has_iso20022_payment_methods",
    )
    has_iso20022_payment_method = fields.Boolean(
        compute="_compute_has_iso20022_payment_methods",
    )
    iso20022_default_priority = fields.Selection(
        selection=[
            ("NORM", "NORM - Normal"),
            ("HIGH", "HIGH - High"),
            ("URGP", "URGP - Critical urgency"),
            ("SVDA", "SVDA - Same day"),
        ],
        required=True,
        default="NORM",
        string="Default Priority",
    )
    iso20022_charge_bearer = fields.Selection(
        selection=[
            ("SLEV", "Following service level"),
            ("SHAR", "Shared"),
            ("DEBT", "Borrower"),
            ("CRED", "Lender"),
        ],
        default="SHAR",
        string="ISO 20022 Charge Bearer",
    )

    @api.depends("outbound_payment_method_line_ids.code")
    def _compute_has_iso20022_payment_methods(self) -> None:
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
        # Strip every ISO 20022 code returned by super() (the co-installed
        # account_payment_mode adds all of them indiscriminately) and only
        # re-add the single first available method for this journal.
        res = res.filtered(lambda method: method.code not in ISO20022_CODES)
        for code in ISO20022_METHOD_ORDER:
            if not self._is_payment_method_available(code):
                continue
            method = self.env.ref(METHOD_XMLIDS[code], raise_if_not_found=False)
            if method:
                res |= method
            break
        return res

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------
    def _get_sepa_ct_to_send_domain(self, journal) -> list:
        return [
            ("journal_id", "=", journal.id),
            ("payment_type", "=", "outbound"),
            ("state", "in", ("in_process", "paid")),
            ("is_sent", "=", False),
            ("is_matched", "=", False),
            ("payment_method_line_id.code", "=", "sepa_ct"),
        ]

    def _get_journal_dashboard_data_batched(self) -> dict:
        res = super()._get_journal_dashboard_data_batched()
        Payment = self.env["account.payment"]
        for journal in self:
            data = res.get(journal.id)
            if data is None:
                continue
            data["num_sepa_ct_to_send"] = Payment.search_count(
                self._get_sepa_ct_to_send_domain(journal)
            )
        return res

    def action_sepa_ct_to_send(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "account.action_account_payments"
        )
        action["domain"] = self._get_sepa_ct_to_send_domain(self)
        action["views"] = [(False, "list"), (False, "form")]
        return action

    # ==================================================================
    # XML generator helpers
    # ==================================================================
    @api.model
    def get_document_namespace(
        self, payment_method_code: str, pain_version: str | None = None
    ) -> str:
        version = str(pain_version or payment_method_code or "pain.001.001.09")
        if payment_method_code == "iso20022_us" or version.startswith("pain.001.001.03"):
            return PAIN_001_NS["pain.001.001.03"]
        return PAIN_001_NS["pain.001.001.09"]

    @api.model
    def _get_schema_location(
        self, payment_method_code: str, pain_version: str | None = None
    ) -> str:
        version = str(pain_version or payment_method_code or "pain.001.001.09")
        if payment_method_code == "iso20022_us" or version.startswith("pain.001.001.03"):
            filename = "pain.001.001.03.xsd"
        else:
            filename = "pain.001.001.09.xsd"
        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "schemas",
            filename,
        )

    @api.model
    def _get_bool_param(self, key: str, default: bool = False) -> bool:
        """Return a boolean system parameter with an explicit default."""
        value = self.env["ir.config_parameter"].sudo().get_str(key)
        if value in ("", False, None):
            return default
        return value in ("True", "true", "1")

    @api.model
    def _should_use_pain_09(self, payment_method_line) -> bool:
        """Return True when the pain.001.001.09 flavour must be used."""
        if not payment_method_line:
            return True
        code = payment_method_line.code
        pain_version = payment_method_line.sepa_pain_version or "pain.001.001.09"
        # United States payments always use pain.001.001.03.
        if code == "iso20022_us":
            return False
        if code == "sepa_ct":
            return pain_version == "pain.001.001.09"
        if code in ("iso20022_ch", "iso20022_se"):
            return not str(pain_version).startswith("pain.001.001.03")
        if code == "iso20022":
            if str(pain_version).startswith("pain.001.001.03"):
                return False
            force_pain_09 = self._get_bool_param(
                "account_iso20022.force_iso_20022_pain_09", default=True
            )
            if force_pain_09:
                return True
            return pain_version == "pain.001.001.09"
        return pain_version == "pain.001.001.09"

    @api.model
    def _get_CtrlSum(self, group_header, payments, currency=None) -> None:
        total = sum(payments.mapped("amount"))
        etree.SubElement(group_header, "CtrlSum").text = f"{total:.2f}"

    @api.model
    def _get_InitgPty(
        self,
        group_header,
        company,
        payment_method_code: str = "sepa_ct",
        pain09: bool = True,
        pain_version: str = "pain.001.001.09",
    ):
        InitgPty = etree.SubElement(group_header, "InitgPty")
        name = company.iso20022_initiating_party_name
        if not name:
            name = epc_sanitize_text(company.partner_id.name or company.name, 70)
        austrian = "austrian" in str(pain_version)
        # Swedish profile: no <Nm>, identification only.
        if payment_method_code == "iso20022_se" and not austrian:
            if company.iso20022_orgid_id:
                bic = company.partner_id.bank_ids[:1].bank_bic or ""
                Id = etree.SubElement(InitgPty, "Id")
                OrgId = etree.SubElement(Id, "OrgId")
                Othr = etree.SubElement(OrgId, "Othr")
                etree.SubElement(Othr, "Id").text = \
                    company.iso20022_orgid_id[:35]
                SchmeNm = etree.SubElement(Othr, "SchmeNm")
                etree.SubElement(SchmeNm, "Cd").text = "BANK" if bic else "CUST"
            return InitgPty
        etree.SubElement(InitgPty, "Nm").text = (name or "")[:70]
        self._add_org_id_identification(
            InitgPty, company, pain09, austrian=austrian
        )
        return InitgPty

    @api.model
    def _add_org_id_identification(
        self, parent, company, pain09: bool, austrian: bool = False
    ):
        """Append <Id><OrgId>...</OrgId></Id> following the XSD ordering."""
        org_id = company.iso20022_orgid_id
        lei = company.iso20022_lei if pain09 else False
        if not org_id and not lei:
            return
        OrgId = etree.SubElement(etree.SubElement(parent, "Id"), "OrgId")
        if lei:
            # <LEI> comes before <Othr> in OrganisationIdentification29.
            etree.SubElement(OrgId, "LEI").text = lei
        if org_id:
            Othr = etree.SubElement(OrgId, "Othr")
            etree.SubElement(Othr, "Id").text = org_id[:35]
            if not austrian and company.iso20022_orgid_issr:
                etree.SubElement(Othr, "Issr").text = \
                    company.iso20022_orgid_issr[:35]

    @api.model
    def _get_PmtTpInf(
        self,
        pmt_inf,
        journal,
        payments,
        sct_generic: bool = False,
        payment_method_code: str | None = None,
        pain_version: str | None = None,
    ):
        PmtTpInf = etree.SubElement(pmt_inf, "PmtTpInf")
        self._get_SvcLvlText(
            PmtTpInf, journal, payments, sct_generic, payment_method_code
        )
        return PmtTpInf

    @api.model
    def _get_svc_level_code(self, payments, sct_generic: bool, code: str) -> str:
        payment = payments[0]
        priority = payment.iso20022_priority or "NORM"
        ch_force_sepa = self._get_bool_param("iso20022_ch_force_sepa")
        force_sepa_for_eur = self._get_bool_param(
            "account_iso20022.force_sepa_for_eur"
        )
        is_eur = payment.currency_id.name == "EUR"
        if sct_generic or code == "sepa_ct" or (force_sepa_for_eur and is_eur):
            return "SEPA"
        if code == "iso20022_ch":
            if ch_force_sepa and is_eur:
                return "SEPA"
        return "URGP" if priority in ("HIGH", "URGP") else "NURG"

    @api.model
    def _get_SvcLvlText(
        self,
        PmtTpInf,
        journal,
        payments,
        sct_generic: bool = False,
        payment_method_code: str | None = None,
    ):
        code = payment_method_code or payments[0].payment_method_line_id.code
        SvcLvl = etree.SubElement(PmtTpInf, "SvcLvl")
        etree.SubElement(SvcLvl, "Cd").text = self._get_svc_level_code(
            payments, sct_generic, code
        )

    @api.model
    def _get_CtgyPurp(self, PmtTpInf, journal, payments) -> None:
        pass

    @api.model
    def _get_LclInstrm(
        self, PmtTpInf, journal, payments, payment_method_code: str | None = None
    ):
        code = payment_method_code or payments[0].payment_method_line_id.code
        if code == "iso20022_us":
            LclInstrm = etree.SubElement(PmtTpInf, "LclInstrm")
            etree.SubElement(LclInstrm, "Cd").text = "CCD"
            return
        local_code = self.env["ir.config_parameter"].sudo().get_str(
            "account_iso20022.local_instrument_code",
        )
        if local_code:
            LclInstrm = etree.SubElement(PmtTpInf, "LclInstrm")
            etree.SubElement(LclInstrm, "Prtry").text = local_code[:35]

    @api.model
    def _get_execution_date(self, payments) -> str:
        today = fields.Date.context_today(self)
        if payments:
            return _iso_date(payments[0].date or today)
        return _iso_date(today)

    @api.model
    def _get_ReqdExctnDt_content(self, pmt_inf, journal, payments, pain09):
        ReqdExctnDt = etree.SubElement(pmt_inf, "ReqdExctnDt")
        execution_date = self._get_execution_date(payments)
        if pain09:
            # pain.001.001.09 wraps the date in a single <Dt> child.
            etree.SubElement(ReqdExctnDt, "Dt").text = execution_date
        else:
            # pain.001.001.03 carries the ISO date as direct text.
            ReqdExctnDt.text = execution_date

    @api.model
    def _get_Dbtr(
        self,
        pmt_inf,
        journal,
        payments,
        pain09,
        payment_method_code: str | None = None,
        pain_version: str | None = None,
    ):
        Dbtr = etree.SubElement(pmt_inf, "Dbtr")
        company = journal.company_id
        partner = company.partner_id
        code = payment_method_code or payments[0].payment_method_line_id.code
        etree.SubElement(Dbtr, "Nm").text = epc_sanitize_text(
            partner.name or company.name, 70
        )
        # XSD order inside PartyIdentification: Nm, PstlAdr, Id.
        self._get_PstlAdr(Dbtr, partner, pain09, code)
        if code == "iso20022_ch":
            # Swiss profile: the debtor is identified by its account only.
            return Dbtr
        if code == "iso20022_us":
            Id = etree.SubElement(Dbtr, "Id")
            OrgId = etree.SubElement(Id, "OrgId")
            Othr = etree.SubElement(OrgId, "Othr")
            ident = (
                company.iso20022_orgid_id
                or company.vat
                or (company.name or "")
            )[:35]
            etree.SubElement(Othr, "Id").text = ident or "NOTPROVIDED"
            SchmeNm = etree.SubElement(Othr, "SchmeNm")
            etree.SubElement(SchmeNm, "Cd").text = "CHID"
            return Dbtr
        austrian = "austrian" in str(pain_version or "")
        self._add_org_id_identification(Dbtr, company, pain09, austrian)
        return Dbtr

    @api.model
    def _get_account_identification(self, parent, account_number: str, iban: bool):
        """Append <Id> with either <IBAN> or <Othr><Id>...</Id></Othr>."""
        Id = etree.SubElement(parent, "Id")
        number = normalize_iban(account_number or "")
        if (iban or IBAN_RE.match(number)) and len(number) <= 34:
            etree.SubElement(Id, "IBAN").text = number
            return Id
        etree.SubElement(etree.SubElement(Id, "Othr"), "Id").text = (
            (account_number or "").replace(" ", "").upper()[:34] or "NOTPROVIDED"
        )
        return Id

    @api.model
    def _get_DbtrAcct(self, pmt_inf, journal, payments, pain09):
        DbtrAcct = etree.SubElement(pmt_inf, "DbtrAcct")
        self._get_DbtrAcctOthr(DbtrAcct, journal.bank_account_id, pain09)

    @api.model
    def _get_DbtrAcctOthr(self, DbtrAcct, bank_account, pain09):
        self._get_account_identification(
            DbtrAcct,
            bank_account.account_number,
            bank_account.account_type == "iban",
        )

    @api.model
    def _get_DbtrAgt(self, pmt_inf, journal, pain09):
        DbtrAgt = etree.SubElement(pmt_inf, "DbtrAgt")
        FinInstnId = etree.SubElement(DbtrAgt, "FinInstnId")
        bank_account = journal.bank_account_id
        bic = self._get_cleaned_bic_code(bank_account.bank_bic)
        if bic:
            etree.SubElement(FinInstnId, self._get_bic_tag(pain09)).text = bic
        else:
            # DbtrAgt is mandatory: fall back on NOTPROVIDED.
            Othr = etree.SubElement(FinInstnId, "Othr")
            etree.SubElement(Othr, "Id").text = "NOTPROVIDED"

    @api.model
    def _get_ChrgBr(self, pmt_inf, payments):
        bearer = payments[0].iso20022_charge_bearer or "SLEV"
        etree.SubElement(pmt_inf, "ChrgBr").text = bearer

    @api.model
    def _get_PmtId(self, parent, payment, payment_method_code, pain09):
        PmtId = etree.SubElement(parent, "PmtId")
        instr_id = (payment.name or "")[:35]
        if payment_method_code == "iso20022_us":
            instr_id = sanitize_us_instr_id(instr_id)
        if instr_id:
            etree.SubElement(PmtId, "InstrId").text = instr_id
        end_to_end = (payment.name or "")[:35]
        etree.SubElement(PmtId, "EndToEndId").text = end_to_end or "NOTPROVIDED"
        # <UETR> only exists in the pain.001.001.09 XSD.
        if pain09 and payment_method_code == "iso20022":
            uetr = payment.iso20022_uetr or ""
            if not _is_uuid4(uetr):
                uetr = str(uuid.uuid4())
            etree.SubElement(PmtId, "UETR").text = uetr
        elif pain09 and _is_uuid4(payment.iso20022_uetr):
            etree.SubElement(PmtId, "UETR").text = payment.iso20022_uetr
        return PmtId

    @api.model
    def _get_Amt(self, parent, payment):
        Amt = etree.SubElement(parent, "Amt")
        InstdAmt = etree.SubElement(Amt, "InstdAmt")
        InstdAmt.set("Ccy", payment.currency_id.name or "EUR")
        InstdAmt.text = f"{payment.amount:.2f}"

    @api.model
    def _get_CdtTrfTxInf(
        self,
        pmt_inf,
        payment,
        journal,
        pain09,
        sct_generic: bool = False,
        payment_method_code: str | None = None,
        pain_version: str | None = None,
        uniform_bearer: bool = True,
    ):
        """Append one <CdtTrfTxInf> transaction element for a payment."""
        code = payment_method_code or payment.payment_method_line_id.code
        version = str(pain_version or "")
        bank_account = payment.partner_bank_id
        tx_inf = etree.SubElement(pmt_inf, "CdtTrfTxInf")
        self._get_PmtId(tx_inf, payment, code, pain09)
        self._get_Amt(tx_inf, payment)
        if not uniform_bearer:
            etree.SubElement(tx_inf, "ChrgBr").text = (
                payment.iso20022_charge_bearer or "SLEV"
            )
        self._get_CdtrAgt(
            tx_inf, bank_account, pain09, code, version, payment
        )
        Cdtr = etree.SubElement(tx_inf, "Cdtr")
        creditor_partner = self._get_creditor_partner(payment)
        etree.SubElement(Cdtr, "Nm").text = epc_sanitize_text(
            creditor_partner.name or "", 70
        )
        self._get_PstlAdr(Cdtr, creditor_partner, pain09, code)
        CdtrAcct = etree.SubElement(tx_inf, "CdtrAcct")
        self._get_CdtrAcct(CdtrAcct, bank_account, pain09)
        self._get_RmtInf(tx_inf, payment, code)
        return tx_inf

    @api.model
    def _get_creditor_partner(self, payment):
        """Third party beneficiary payments bill a different creditor."""
        bank_account = payment.partner_bank_id
        if bank_account and bank_account.is_third_party:
            beneficiary = bank_account.third_party_beneficiary_id
            if beneficiary:
                return beneficiary
        return payment.partner_id.commercial_partner_id

    @api.model
    def _get_CdtrAgt(
        self,
        pmt_inf,
        bank_account,
        pain09,
        payment_method_code: str = "sepa_ct",
        pain_version: str = "",
        payment=None,
    ):
        """Emit <CdtrAgt> following the regional rules."""
        if not self._should_emit_CdtrAgt(
            bank_account, pain09, payment_method_code, pain_version, payment
        ):
            return None
        CdtrAgt = etree.SubElement(pmt_inf, "CdtrAgt")
        FinInstnId = etree.SubElement(CdtrAgt, "FinInstnId")
        self._get_FinInstnId(
            FinInstnId, bank_account, pain09, payment_method_code, payment,
            pain_version,
        )
        return CdtrAgt

    @api.model
    def _should_emit_CdtrAgt(
        self, bank_account, pain09, payment_method_code, pain_version, payment=None
    ) -> bool:
        bic = (bank_account.bank_bic or "").strip()
        clearing = (bank_account.clearing_number or "").strip()
        if self._is_german_profile(pain_version) or \
                payment_method_code == "iso20022_us":
            return True
        if payment_method_code == "iso20022_ch":
            return bool(bic or clearing)
        # SEPA / generic ISO 20022: only when the BIC (or LEI) is known.
        if bic:
            return True
        if pain09 and payment:
            creditor = self._get_creditor_partner(payment)
            return bool(getattr(creditor, "iso20022_lei", False))
        return False

    @api.model
    def _is_german_profile(self, pain_version) -> bool:
        return "pain.001.001.03.de" in str(pain_version or "")

    @api.model
    def _skip_CdtrAgt(self, bank_account, pain09, payment_method_code="sepa_ct"):
        return not self._should_emit_CdtrAgt(
            bank_account, pain09, payment_method_code, ""
        )

    @api.model
    def _get_FinInstnId(
        self, parent, bank_account, pain09, payment_method_code="sepa_ct",
        payment=None, pain_version="",
    ):
        """Populate an already created <FinInstnId> element."""
        bic = self._get_cleaned_bic_code(bank_account.bank_bic)
        german = self._is_german_profile(pain_version)
        if bic:
            etree.SubElement(parent, self._get_bic_tag(pain09)).text = bic
        clearing = (bank_account.clearing_number or "").strip()
        if payment_method_code == "iso20022_us" and clearing:
            self._get_ClrSysMmbId(parent, clearing, "USABA")
        elif payment_method_code == "iso20022_ch" and not bic and clearing:
            # A Swiss BIC excludes the clearing system member id.
            self._get_ClrSysMmbId(parent, clearing, "CHBCC")
        if pain09 and payment:
            lei = getattr(
                self._get_creditor_partner(payment), "iso20022_lei", False
            )
            if lei:
                # <LEI> sits strictly after <ClrSysMmbId> and before <PstlAdr>/<Othr>.
                etree.SubElement(parent, "LEI").text = lei
        if payment_method_code == "iso20022_us":
            country = self._get_country_code(
                bank_account.partner_id or (payment and payment.partner_id)
            )
            if country:
                PstlAdr = etree.SubElement(parent, "PstlAdr")
                etree.SubElement(PstlAdr, "Ctry").text = country
        elif german and not bic:
            Othr = etree.SubElement(parent, "Othr")
            etree.SubElement(Othr, "Id").text = "NOTPROVIDED"
        return parent

    @api.model
    def _get_ClrSysMmbId(self, parent, clearing: str, code: str):
        ClrSysMmbId = etree.SubElement(parent, "ClrSysMmbId")
        ClrSysId = etree.SubElement(ClrSysMmbId, "ClrSysId")
        etree.SubElement(ClrSysId, "Cd").text = code[:5]
        etree.SubElement(ClrSysMmbId, "MmbId").text = clearing[:35]

    @api.model
    def _get_CdtrAcct(self, CdtrAcct, bank_account, pain09):
        self._get_account_identification(
            CdtrAcct,
            bank_account.account_number,
            bank_account.account_type == "iban",
        )

    @api.model
    def _get_CdtrAcctIdOthr(self, CdtrAcct, bank_account, pain09):
        self._get_CdtrAcct(CdtrAcct, bank_account, pain09)

    @api.model
    def _get_RmtInf(self, pmt_inf, payment, payment_method_code="sepa_ct"):
        RmtInf = etree.SubElement(pmt_inf, "RmtInf")
        # Structured remittance (Belgian structured mod 97, QR-IBAN, RF, ...).
        strd = self.get_strd_tree(payment)
        if strd is not False and strd is not None:
            RmtInf.append(strd)
            return RmtInf
        text = sanitize_ustrd(
            payment.memo or payment.name or "",
            is_us=(payment_method_code == "iso20022_us"),
        )
        if not text:
            # <RmtInf> is optional: never emit an empty <Ustrd>.
            pmt_inf.remove(RmtInf)
            return None
        self._get_RmtInf_content(RmtInf, payment, payment_method_code)
        return RmtInf

    @api.model
    def _get_RmtInf_content(self, RmtInf, payment, payment_method_code="sepa_ct"):
        ref = payment.memo or payment.name or ""
        text = sanitize_ustrd(
            ref, is_us=(payment_method_code == "iso20022_us")
        )
        etree.SubElement(RmtInf, "Ustrd").text = text or " "

    @api.model
    def get_strd_tree(self, payment):
        """Return a structured remittance <Strd> tree or False."""
        bank_account = payment.partner_bank_id
        creditor_iban = normalize_iban(
            bank_account.account_number if bank_account else ""
        )
        info = detect_structured_reference(payment.memo or "", creditor_iban)
        if not info:
            return False
        Strd = etree.Element("Strd")
        CdtrRefInf = etree.SubElement(Strd, "CdtrRefInf")
        Tp = etree.SubElement(CdtrRefInf, "Tp")
        CdOrPrtry = etree.SubElement(Tp, "CdOrPrtry")
        if info.get("cd"):
            etree.SubElement(CdOrPrtry, "Cd").text = info["cd"][:35]
        else:
            etree.SubElement(CdOrPrtry, "Prtry").text = info["prtry"][:35]
        if info.get("issr"):
            etree.SubElement(Tp, "Issr").text = info["issr"][:35]
        etree.SubElement(CdtrRefInf, "Ref").text = info["ref"][:35]
        return Strd

    @api.model
    def _get_country_code(self, partner) -> str:
        code = (getattr(partner, "country_id", None) and partner.country_id.code) or ""
        code = code.upper()
        if code == "XI":
            # Northern Ireland is reported as GB in ISO 20022.
            return "GB"
        return code if len(code) == 2 else ""

    @api.model
    def _normalise_country_code(self, code) -> str:
        code = (code or "").upper()
        if code == "XI":
            # Northern Ireland is reported as GB in ISO 20022.
            return "GB"
        return code if len(code) == 2 else ""

    @api.model
    def _get_address_candidates(self, partner) -> list:
        """Return address dictionaries for a partner, employee address first."""
        partner.ensure_one()
        get_all_addr = getattr(partner, "_get_all_addr", None)
        if callable(get_all_addr):
            candidates = get_all_addr()
            if isinstance(candidates, list) and candidates:
                return candidates
        return [{
            "street": partner.street,
            "street2": partner.street2,
            "zip": partner.zip,
            "city": partner.city,
            "country": partner.country_id.code,
        }]

    @api.model
    def _raise_missing_country_error(self, partner) -> None:
        label = partner.display_name or partner.name or ""
        if partner.is_company:
            message = _(
                "The company partner '%(partner)s' has no country configured. "
                "Set a country on the company address before generating "
                "ISO 20022 files.",
                partner=label,
            )
        else:
            message = _(
                "The individual employee contact '%(partner)s' has no country "
                "configured. Set a country on the contact or employee address "
                "before generating ISO 20022 files.",
                partner=label,
            )
        raise UserError(message)

    @api.model
    def _resolve_postal_address(self, partner, payment_method_code):
        """Return the address dictionary that qualifies for the method.

        Swedish payments require both country and city; when no address
        qualifies, None is returned and the caller omits the block. A Swedish
        party with no country configured raises the missing-country error,
        while the other payment methods keep the baseline lookup behaviour.
        """
        candidates = self._get_address_candidates(partner)
        with_country = [
            address
            for address in candidates
            if self._normalise_country_code(address.get("country"))
        ]
        if payment_method_code == "iso20022_se":
            for address in with_country:
                if address.get("city"):
                    return address
            if not with_country:
                self._raise_missing_country_error(partner)
            return None
        # Other methods keep the baseline lookup behaviour: prefer an address
        # with both country and city, then a country-bearing address, then any
        # address with a city, then the first available address.
        for address in with_country:
            if address.get("city"):
                return address
        if with_country:
            return with_country[0]
        for address in candidates:
            if address.get("city"):
                return address
        return candidates[0]

    @api.model
    def _get_PstlAdr(
        self, parent, partner, pain09: bool = True,
        payment_method_code: str | None = None,
    ):
        chosen = self._resolve_postal_address(partner, payment_method_code)
        if chosen is None:
            return None
        PstlAdr = etree.SubElement(parent, "PstlAdr")
        if pain09 and payment_method_code == "sepa_ct":
            self._fill_structured_postal_address(PstlAdr, chosen)
        else:
            self._fill_generic_postal_address(PstlAdr, chosen)
        if not len(PstlAdr):
            parent.remove(PstlAdr)
            return None
        return PstlAdr

    @api.model
    def get_postal_address(
        self, PstlAdr, partner, pain09: bool = True,
        payment_method_code: str | None = None,
    ):
        """Write the resolved postal address elements into an existing block."""
        chosen = self._resolve_postal_address(partner, payment_method_code)
        if chosen is None:
            return None
        if pain09 and payment_method_code == "sepa_ct":
            self._fill_structured_postal_address(PstlAdr, chosen)
        else:
            self._fill_generic_postal_address(PstlAdr, chosen)
        return PstlAdr if len(PstlAdr) else None

    @api.model
    def _fill_generic_postal_address(self, PstlAdr, address: dict) -> None:
        """Emit the shared postal-address elements in ISO 20022 order.

        Source lengths are capped before the EPC sanitiser runs, so the
        emitted string can be longer when transliteration expands letters.
        """
        zip_code = (address.get("zip") or "")[:16]
        if zip_code:
            sanitized = epc_sanitize_text(zip_code)
            if sanitized:
                etree.SubElement(PstlAdr, "PstCd").text = sanitized
        town = (address.get("city") or "")[:35]
        if town:
            sanitized = epc_sanitize_text(town)
            if sanitized:
                etree.SubElement(PstlAdr, "TwnNm").text = sanitized
        country = self._normalise_country_code(address.get("country"))
        if country:
            etree.SubElement(PstlAdr, "Ctry").text = country
        street_parts = [
            part
            for part in (address.get("street"), address.get("street2"))
            if part
        ]
        if street_parts:
            line = epc_sanitize_text(", ".join(street_parts)[:70])
            if line:
                etree.SubElement(PstlAdr, "AdrLine").text = line

    @api.model
    def _fill_structured_postal_address(self, PstlAdr, address: dict) -> None:
        """Emit the dedicated pain version 09 structured address elements."""
        street, number = split_street_and_number(address.get("street") or "")
        if street:
            etree.SubElement(PstlAdr, "StrtNm").text = street
        if number:
            etree.SubElement(PstlAdr, "BldgNb").text = number
        zip_code = (address.get("zip") or "")[:16]
        if zip_code:
            etree.SubElement(PstlAdr, "PstCd").text = zip_code
        town = (address.get("city") or "")[:35]
        if town:
            etree.SubElement(PstlAdr, "TwnNm").text = epc_sanitize_text(town)
        country = self._normalise_country_code(address.get("country"))
        if country:
            etree.SubElement(PstlAdr, "Ctry").text = country

    @api.model
    def _get_cleaned_bic_code(self, bic: str | bool) -> str:
        cleaned = clean_bic(bic)
        if not cleaned:
            return ""
        try:
            validate_bic_format(bic)
        except ValueError as error:
            raise UserError(_(
                "Invalid BIC code '%s'. A valid BIC must have 8 or 11 "
                "characters.",
                bic,
            )) from error
        return cleaned

    @api.model
    def _get_regex_for_bic_code(self):
        return re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")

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
    def _group_payments(self, payments) -> list:
        """Group payments into <PmtInf> blocks (deterministic order)."""
        today = fields.Date.context_today(self)
        groups: dict = {}
        keys: list = []
        for payment in payments:
            key = (
                max(payment.date or today, today),
                payment.currency_id.id,
                payment.iso20022_priority or "NORM",
                payment.payment_method_line_id.code == "sepa_ct",
            )
            if key not in groups:
                groups[key] = self.env["account.payment"]
                keys.append(key)
            groups[key] |= payment
        return [groups[key] for key in keys]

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
        code = payment_method_line.code or payment_method_code
        pain09 = self._should_use_pain_09(payment_method_line)
        if pain09:
            pain_version = "pain.001.001.09"
        else:
            raw_ver = str(payment_method_line.sepa_pain_version or "")
            pain_version = (
                raw_ver
                if raw_ver.startswith("pain.001.001.03")
                else "pain.001.001.03"
            )
        namespace = self.get_document_namespace(payment_method_code, pain_version)

        Document = etree.Element("Document", nsmap={None: namespace})
        CstmrCdtTrfInitn = etree.SubElement(Document, "CstmrCdtTrfInitn")

        # ---------------- Group header ----------------
        GrpHdr = etree.SubElement(CstmrCdtTrfInitn, "GrpHdr")
        # Max35Text: uuid4().hex is 32 chars (a hyphenated uuid is 36!).
        etree.SubElement(GrpHdr, "MsgId").text = uuid.uuid4().hex
        etree.SubElement(GrpHdr, "CreDtTm").text = \
            fields.Datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        etree.SubElement(GrpHdr, "NbOfTxs").text = str(len(payments))
        self._get_CtrlSum(GrpHdr, payments, payments[0].currency_id)
        self._get_InitgPty(
            GrpHdr, company, code, pain09, pain_version
        )

        # ---------------- Payment information ----------------
        for index, group in enumerate(self._group_payments(payments), start=1):
            self._get_PmtInf(
                CstmrCdtTrfInitn,
                group,
                journal,
                payment_method_code,
                batch_booking,
                sct_generic,
                pain09,
                pain_version,
                index,
            )
        return Document

    @api.model
    def _get_PmtInf(
        self,
        parent,
        payments,
        journal,
        payment_method_code: str,
        batch_booking: bool = False,
        sct_generic: bool = False,
        pain09: bool = True,
        pain_version: str = "pain.001.001.09",
        index: int = 1,
    ):
        """Append one <PmtInf> block with all its <CdtTrfTxInf> children."""
        code = payments[0].payment_method_line_id.code or payment_method_code
        PmtInf = etree.SubElement(parent, "PmtInf")
        etree.SubElement(PmtInf, "PmtInfId").text = f"PMT-{index:04d}-{uuid.uuid4().hex[:12]}"[:35]
        etree.SubElement(PmtInf, "PmtMtd").text = "TRF"
        # BtchBookg belongs to PmtInf (never to GrpHdr).
        etree.SubElement(PmtInf, "BtchBookg").text = (
            "true" if batch_booking else "false"
        )
        etree.SubElement(PmtInf, "NbOfTxs").text = str(len(payments))
        etree.SubElement(
            PmtInf, "CtrlSum"
        ).text = f"{sum(payments.mapped('amount')):.2f}"
        PmtTpInf = self._get_PmtTpInf(
            PmtInf, journal, payments, sct_generic, code, pain_version
        )
        self._get_LclInstrm(PmtTpInf, journal, payments, code)
        self._get_ReqdExctnDt_content(PmtInf, journal, payments, pain09)
        self._get_Dbtr(PmtInf, journal, payments, pain09, code, pain_version)
        self._get_DbtrAcct(PmtInf, journal, payments, pain09)
        self._get_DbtrAgt(PmtInf, journal, pain09)
        bearers = {
            payment.iso20022_charge_bearer or "SLEV"
            for payment in payments
        }
        uniform_bearer = len(bearers) <= 1
        if uniform_bearer:
            etree.SubElement(PmtInf, "ChrgBr").text = next(iter(bearers))
        for payment in payments:
            self._get_CdtTrfTxInf(
                PmtInf,
                payment,
                journal,
                pain09,
                sct_generic=sct_generic,
                payment_method_code=code,
                pain_version=pain_version,
                uniform_bearer=uniform_bearer,
            )
        return PmtInf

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
