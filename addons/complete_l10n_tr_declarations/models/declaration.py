# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Türkiye e-Beyanname tax declarations (KDV-1, KDV-2, MUHSGK withholding, Stamp Tax)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from .account_tax import (
    DEFAULT_KDV1_WH_CODE_BY_FRACTION,
    DEFAULT_KDV2_WH_CODE_BY_FRACTION,
)
from .gib_xml import (
    SCHEMA_META,
    build_damga_xml,
    build_kdv1_xml,
    build_kdv2_xml,
    build_muhsgk_xml,
    validate_gib_xml,
)
from .res_company import extract_tr_tax_ids, split_ebyn_title

DECLARATION_TYPES = [
    ("kdv1", "KDV-1 (Value Added Tax)"),
    ("kdv2", "KDV-2 (Withheld / Reverse-Charge VAT)"),
    ("muhsgk", "MUHSGK (Withholding Tax)"),
    ("damga", "Damga Vergisi (Stamp Tax)"),
]

PERIOD_TYPES = [
    ("aylik", "Monthly (Aylık)"),
    ("3aylik", "Quarterly (3 Aylık)"),
]

MONTH_SELECTION = [(str(m), f"{m:02d}") for m in range(1, 13)]

LINE_SECTIONS = [
    ("kdv1_standard", "KDV-1 Domestic Sales"),
    ("kdv1_partial_wh", "KDV-1 Partial Withholding Sales"),
    ("kdv1_exempt", "KDV-1 Full Exemptions"),
    ("kdv1_deduction", "KDV-1 Deductions"),
    ("kdv1_deduction_od", "KDV-1 Input VAT by Rate"),
    ("kdv2_full_wh", "KDV-2 Full Withholding"),
    ("kdv2_partial_wh", "KDV-2 Partial Withholding"),
    ("kdv2_vendor", "KDV-2 Withheld Vendors"),
    ("muhsgk_summary", "MUHSGK Tax Base Summary"),
    ("muhsgk_payment", "MUHSGK Payee Details"),
    ("damga_paper", "Stamp Tax Papers"),
]

MUHSGK_DOC_TYPES = [
    ("0", "None (Yok)"),
    ("1", "Freelance Receipt (S.M. Makbuz)"),
    ("2", "Producer Receipt (M. Makbuz)"),
    ("3", "Expense Voucher (Gider Pusulası)"),
    ("4", "Invoice (Fatura)"),
    ("5", "Other (Diğer)"),
    ("6", "No Freelance Receipt"),
]


class CompleteTrDeclaration(models.Model):
    _name = "complete.tr.declaration"
    _description = "Türkiye Tax Declaration (e-Beyanname)"
    _order = "year desc, month desc, declaration_type, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
        readonly=True,
    )
    declaration_type = fields.Selection(
        selection=DECLARATION_TYPES,
        required=True,
        default="kdv1",
        index=True,
    )
    period_type = fields.Selection(
        selection=PERIOD_TYPES,
        required=True,
        default="aylik",
    )
    year = fields.Integer(
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
    month = fields.Selection(
        selection=MONTH_SELECTION,
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
        help="Declaration month (for quarterly MUHSGK, select the ending month: 03, 06, 09, 12).",
    )
    date_from = fields.Date(compute="_compute_dates", store=True)
    date_to = fields.Date(compute="_compute_dates", store=True)
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("computed", "Computed"),
            ("confirmed", "Confirmed"),
        ],
        default="draft",
        required=True,
        readonly=True,
        copy=False,
    )
    schema_version = fields.Char(compute="_compute_schema_version")

    # Editable inputs & adjustments
    previous_period_carried_vat = fields.Monetary(
        string="Carried Forward from Previous Period (101)",
        currency_field="currency_id",
        help="Prior period carried-forward VAT (Önceki Dönemden Devreden KDV).",
    )
    additional_vat = fields.Monetary(
        string="Additional VAT (İlave Edilecek KDV)",
        currency_field="currency_id",
    )
    credit_card_sales = fields.Monetary(
        string="Credit Card Sales (Kredi Kartı)",
        currency_field="currency_id",
    )
    has_no_declaration = fields.Boolean(
        string="Nil Declaration (Beyanım Yok)",
        help="Generate a nil declaration when there are no taxable lines for the period.",
    )
    notes = fields.Text()

    # Computed summary amounts
    total_base = fields.Monetary(string="Total Tax Base", currency_field="currency_id")
    calculated_vat = fields.Monetary(string="Calculated Tax", currency_field="currency_id")
    total_vat = fields.Monetary(string="Total Tax (incl. Additional)", currency_field="currency_id")
    total_deductible_vat = fields.Monetary(
        string="Total Deductible VAT", currency_field="currency_id"
    )
    payable_tax = fields.Monetary(string="Payable Tax", currency_field="currency_id")
    payable_stamp_tax = fields.Monetary(string="Payable Stamp Tax", currency_field="currency_id")
    carried_forward_vat = fields.Monetary(
        string="Carried Forward to Next Period", currency_field="currency_id"
    )
    monthly_deliveries = fields.Monetary(
        string="Monthly Deliveries & Services", currency_field="currency_id"
    )
    cumulative_deliveries = fields.Monetary(
        string="Cumulative YTD Deliveries", currency_field="currency_id"
    )
    exempt_deliveries = fields.Monetary(
        string="Exempt Deliveries", currency_field="currency_id"
    )

    line_ids = fields.One2many(
        comodel_name="complete.tr.declaration.line",
        inverse_name="declaration_id",
        string="Declaration Lines",
        copy=False,
    )

    # Generated GİB XML & XSD validation status
    xml_file = fields.Binary(string="GİB e-Beyanname XML", readonly=True, copy=False)
    xml_filename = fields.Char(string="XML Filename", readonly=True, copy=False)
    xsd_valid = fields.Boolean(string="GİB XSD Valid", readonly=True, copy=False)
    xsd_validation_log = fields.Text(string="XSD Validation Result", readonly=True, copy=False)

    @api.depends("declaration_type", "year", "month", "period_type")
    def _compute_name(self):
        labels = dict(DECLARATION_TYPES)
        for rec in self:
            short = (labels.get(rec.declaration_type) or rec.declaration_type or "").split(" ")[0]
            period = f"{rec.year}-{int(rec.month):02d}" if rec.year and rec.month else ""
            if rec.period_type == "3aylik" and rec.month:
                q = (int(rec.month) - 1) // 3 + 1
                period = f"{rec.year}-Q{q}"
            rec.name = f"{short} {period}".strip()

    @api.depends("declaration_type")
    def _compute_schema_version(self):
        for rec in self:
            rec.schema_version = SCHEMA_META.get(rec.declaration_type, ("", ""))[0]

    @api.depends("year", "month", "period_type")
    def _compute_dates(self):
        for rec in self:
            if not rec.year or not rec.month:
                rec.date_from = False
                rec.date_to = False
                continue
            m = int(rec.month)
            if rec.period_type == "3aylik":
                start_month = max(1, m - 2)
            else:
                start_month = m
            last_day = calendar.monthrange(rec.year, m)[1]
            rec.date_from = date(rec.year, start_month, 1)
            rec.date_to = date(rec.year, m, last_day)

    @api.constrains("declaration_type", "period_type", "month", "year")
    def _check_period_rules(self):
        for rec in self:
            if rec.year < 2000 or rec.year > 2100:
                raise ValidationError(_("Year must be between 2000 and 2100."))
            if rec.period_type == "3aylik":
                if rec.declaration_type != "muhsgk":
                    raise ValidationError(
                        _("Quarterly periods (3aylik) are only supported for MUHSGK declarations.")
                    )
                if int(rec.month) not in (3, 6, 9, 12):
                    raise ValidationError(
                        _("For quarterly MUHSGK declarations, select month 03, 06, 09, or 12.")
                    )

    def write(self, vals):
        if not self.env.su and any(r.state == "confirmed" for r in self):
            raise UserError(
                _("Confirmed declarations cannot be modified. Reset to draft first.")
            )
        return super().write(vals)

    def unlink(self):
        if not self.env.su and any(r.state == "confirmed" for r in self):
            raise UserError(
                _("Confirmed declarations cannot be deleted. Reset to draft first.")
            )
        return super().unlink()

    # ------------------------------------------------------------------
    # Period & accounting helpers
    # ------------------------------------------------------------------
    def _check_company_gib_ready(self):
        self.ensure_one()
        vd = self.company_id._tr_gib_resolve_vd_kodu()
        if len(vd) != 6 or not vd.isdigit():
            raise UserError(
                _(
                    "Company '%(company)s' is missing a valid 6-digit GİB Tax Office code. "
                    "Set the Turkish Tax Office or GİB Tax Office Code in Settings.",
                    company=self.company_id.name,
                )
            )
        vkn, tckn = extract_tr_tax_ids(self.company_id.vat)
        if not vkn and not tckn:
            raise UserError(
                _(
                    "Company '%(company)s' must have a 10-digit VKN or 11-digit TCKN in Tax ID.",
                    company=self.company_id.name,
                )
            )
        return vd

    def _previous_kdv1_carry_forward(self) -> float:
        """Look up prior period KDV-1 carry-forward or account 190 balance before date_from."""
        self.ensure_one()
        prev_year = self.year if int(self.month) > 1 else self.year - 1
        prev_month = str(int(self.month) - 1 if int(self.month) > 1 else 12)
        prev = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("declaration_type", "=", "kdv1"),
                ("year", "=", prev_year),
                ("month", "=", prev_month),
                ("state", "=", "confirmed"),
            ],
            limit=1,
        )
        if prev:
            return prev.carried_forward_vat
        # Fallback: closing balance of 190* accounts strictly before date_from
        lines = self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("date", "<", self.date_from),
                ("account_id.code", "=like", "190%"),
            ]
        )
        bal = sum(lines.mapped("balance"))
        return round(max(0.0, bal), 2)

    def _posted_lines_in_range(self, date_from: date, date_to: date):
        return self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("date", ">=", date_from),
                ("date", "<=", date_to),
            ]
        )

    def _tag_sum(self, lines, tag_name: str, sign: float = 1.0) -> float:
        """Sum signed balance of move lines bearing a tax repartition tag matching tag_name."""
        total = 0.0
        for line in lines:
            for tag in line.tax_tag_ids:
                raw = (tag.name or "").strip()
                if not raw:
                    continue
                tag_sign = -1.0 if raw[0] == "-" else 1.0
                bare = raw[1:] if raw[0] in ("+", "-") else raw
                if bare == tag_name:
                    total += line.balance * tag_sign * sign
        return round(total, 2)

    def _compute_kdv1_period_deliveries(self, lines) -> float:
        """Compute total monthly taxable + exempt deliveries from posted move lines."""
        base_std = sum(
            self._tag_sum(lines, f"SAL_BASE_{rate}", sign=-1.0) for rate in (1, 10, 20)
        )
        base_ex = self._tag_sum(lines, "SAL_BASE_0", sign=-1.0)
        return round(max(0.0, base_std) + max(0.0, base_ex), 2)

    # ------------------------------------------------------------------
    # Declaration computation per type
    # ------------------------------------------------------------------
    def _compute_kdv1(self) -> tuple[list[dict], dict]:
        lines = self._posted_lines_in_range(self.date_from, self.date_to)
        vals_list: list[dict] = []

        # 1. Partial withholding sales by fraction (check first to subtract from total SAL_BASE_20)
        wh_base_by_rate: dict[int, float] = defaultdict(float)
        wh_tax_by_rate: dict[int, float] = defaultdict(float)
        partial_wh_rows = []
        for frac_tag in ("2_10", "3_10", "4_10", "5_10", "7_10", "9_10"):
            frac = frac_tag.replace("_", "/")
            num, den = (int(x) for x in frac.split("/"))
            # In CE l10n_tr, SAL_20_BASE_x_10 is on the base line of the negative WH child tax
            # and SAL_20_TAX_x_10 is the withheld portion (negative on invoice -> debit balance).
            base = self._tag_sum(lines, f"SAL_20_BASE_{frac_tag}", sign=-1.0)
            withheld_vat = self._tag_sum(lines, f"SAL_20_TAX_{frac_tag}", sign=1.0)
            if abs(base) < 0.005 and abs(withheld_vat) < 0.005:
                continue
            base = round(max(0.0, base), 2)
            full_vat = round(base * 0.20, 2)
            declared_vat = round(max(0.0, full_vat - max(0.0, withheld_vat)), 2)
            wh_base_by_rate[20] += base
            wh_tax_by_rate[20] += full_vat
            code = DEFAULT_KDV1_WH_CODE_BY_FRACTION.get(frac, "604")
            # Honor custom tr_gib_kdv1_code if user set one on a matching tax
            wh_tax_rec = self.env["account.tax"].search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("tr_gib_kdv_tevkifat_rate", "=", frac),
                    ("tr_gib_kdv1_code", "!=", False),
                ],
                limit=1,
            )
            if wh_tax_rec:
                code = wh_tax_rec.tr_gib_kdv1_code.strip()
            partial_wh_rows.append(
                {
                    "section": "kdv1_partial_wh",
                    "code": code,
                    "description": f"Kısmi Tevkifatlı Satış (%20, {frac})",
                    "rate": 20.0,
                    "withholding_rate": frac,
                    "base_amount": base,
                    "tax_amount": declared_vat,
                }
            )

        # 2. Standard (non-withholding) sales by VAT rate 1%, 10%, 20%
        total_base = 0.0
        calculated_vat = 0.0
        for rate in (1, 10, 20):
            gross_base = self._tag_sum(lines, f"SAL_BASE_{rate}", sign=-1.0)
            gross_tax = self._tag_sum(lines, f"SAL_TAX_{rate}", sign=-1.0)
            std_base = round(max(0.0, gross_base - wh_base_by_rate.get(rate, 0.0)), 2)
            std_tax = round(max(0.0, gross_tax - wh_tax_by_rate.get(rate, 0.0)), 2)
            if std_base > 0 or std_tax > 0:
                vals_list.append(
                    {
                        "section": "kdv1_standard",
                        "code": "1100",
                        "description": f"Yurtiçi Teslim ve Hizmetler (%{rate})",
                        "rate": float(rate),
                        "base_amount": std_base,
                        "tax_amount": std_tax,
                    }
                )
                total_base += std_base
                calculated_vat += std_tax

        for row in partial_wh_rows:
            vals_list.append(row)
            total_base += row["base_amount"]
            calculated_vat += row["tax_amount"]

        # 3. Full exemptions (exports 0% -> SAL_BASE_0, code 301)
        export_base = round(max(0.0, self._tag_sum(lines, "SAL_BASE_0", sign=-1.0)), 2)
        exempt_deliveries = 0.0
        if export_base > 0:
            vals_list.append(
                {
                    "section": "kdv1_exempt",
                    "code": "301",
                    "description": "Mal İhracatı (KDVK 11/1-a)",
                    "rate": 0.0,
                    "base_amount": export_base,
                    "tax_amount": 0.0,
                }
            )
            exempt_deliveries = export_base

        # 4. Input VAT deductions:
        #    101 = Previous period carried forward
        #    108 = Domestic purchases VAT (net of KDV-2 withheld portion)
        #    109 = Reverse-charge / withheld VAT declared under KDV-2
        prev_carry = self.previous_period_carried_vat
        if not prev_carry and self.state == "draft":
            prev_carry = self._previous_kdv1_carry_forward()

        kdv2_wh_total = 0.0
        for frac_tag in ("2_10", "3_10", "4_10", "5_10", "7_10", "9_10", "10_10"):
            kdv2_wh_total += max(0.0, self._tag_sum(lines, f"PUR_20_TAX_{frac_tag}", sign=-1.0))
        kdv2_wh_total = round(kdv2_wh_total, 2)

        pur_by_rate: dict[int, tuple[float, float]] = {}
        gross_pur_vat = 0.0
        for rate in (1, 10, 20):
            p_base = round(max(0.0, self._tag_sum(lines, f"PUR_BASE_{rate}", sign=1.0)), 2)
            p_tax = round(max(0.0, self._tag_sum(lines, f"PUR_TAX_{rate}", sign=1.0)), 2)
            if p_base > 0 or p_tax > 0:
                pur_by_rate[rate] = (p_base, p_tax)
                gross_pur_vat += p_tax

        domestic_ded_vat = round(max(0.0, gross_pur_vat - kdv2_wh_total), 2)
        total_deductible = 0.0

        if prev_carry > 0:
            vals_list.append(
                {
                    "section": "kdv1_deduction",
                    "code": "101",
                    "description": "Önceki Dönemden Devreden İndirilecek KDV",
                    "base_amount": 0.0,
                    "tax_amount": prev_carry,
                }
            )
            total_deductible += prev_carry

        if domestic_ded_vat > 0:
            vals_list.append(
                {
                    "section": "kdv1_deduction",
                    "code": "108",
                    "description": "Yurtiçi Alımlara İlişkin KDV",
                    "base_amount": 0.0,
                    "tax_amount": domestic_ded_vat,
                }
            )
            total_deductible += domestic_ded_vat

        if kdv2_wh_total > 0:
            vals_list.append(
                {
                    "section": "kdv1_deduction",
                    "code": "109",
                    "description": "Sorumlu Sıfatıyla Beyan Edilerek Ödenen KDV",
                    "base_amount": 0.0,
                    "tax_amount": kdv2_wh_total,
                }
            )
            total_deductible += kdv2_wh_total

        # Breakdown by rate for indirilecekKDVODler (code 108)
        for rate, (p_base, p_tax) in sorted(pur_by_rate.items()):
            od_tax = p_tax if rate != 20 else round(max(0.0, p_tax - kdv2_wh_total), 2)
            if od_tax > 0:
                vals_list.append(
                    {
                        "section": "kdv1_deduction_od",
                        "code": "108",
                        "description": f"İndirilecek KDV Dağılımı (%{rate})",
                        "rate": float(rate),
                        "base_amount": p_base,
                        "tax_amount": od_tax,
                    }
                )

        total_base = round(total_base, 2)
        calculated_vat = round(calculated_vat, 2)
        total_vat = round(calculated_vat + (self.additional_vat or 0.0), 2)
        total_deductible = round(total_deductible, 2)
        diff = round(total_vat - total_deductible, 2)
        payable_vat = diff if diff > 0 else 0.0
        carried_forward = abs(diff) if diff < 0 else 0.0

        monthly_deliveries = round(total_base + exempt_deliveries, 2)
        ytd_lines = self._posted_lines_in_range(date(self.year, 1, 1), self.date_to)
        cumulative_deliveries = self._compute_kdv1_period_deliveries(ytd_lines)

        totals = {
            "previous_period_carried_vat": prev_carry,
            "total_base": total_base,
            "calculated_vat": calculated_vat,
            "total_vat": total_vat,
            "total_deductible_vat": total_deductible,
            "payable_tax": payable_vat,
            "payable_stamp_tax": 0.0,
            "carried_forward_vat": carried_forward,
            "monthly_deliveries": monthly_deliveries,
            "cumulative_deliveries": cumulative_deliveries,
            "exempt_deliveries": exempt_deliveries,
        }
        return vals_list, totals

    def _compute_kdv2(self) -> tuple[list[dict], dict]:
        lines = self._posted_lines_in_range(self.date_from, self.date_to)
        vals_list: list[dict] = []
        total_base = 0.0
        total_vat = 0.0

        # Group purchase VAT withholding lines by (fraction, code) and by partner
        summary_buckets: dict[tuple[str, str, bool], list[float]] = defaultdict(lambda: [0.0, 0.0])
        vendor_buckets: dict[tuple[int, str, str, bool], list[float]] = defaultdict(
            lambda: [0.0, 0.0]
        )

        for frac_tag in ("2_10", "3_10", "4_10", "5_10", "7_10", "9_10", "10_10"):
            frac = frac_tag.replace("_", "/")
            is_full = frac == "10/10"
            base_tag = f"PUR_20_BASE_{frac_tag}"
            tax_tag = f"PUR_20_TAX_{frac_tag}"

            # Per-partner aggregation for kesintiler
            partner_ids: set[int] = set()
            by_partner_base: dict[int, float] = defaultdict(float)
            by_partner_tax: dict[int, float] = defaultdict(float)
            code_override = ""

            for ml in lines:
                for tag in ml.tax_tag_ids:
                    raw = (tag.name or "").strip()
                    if not raw:
                        continue
                    tsign = -1.0 if raw[0] == "-" else 1.0
                    bare = raw[1:] if raw[0] in ("+", "-") else raw
                    pid = ml.partner_id.id or 0
                    if bare == base_tag:
                        by_partner_base[pid] += ml.balance * tsign
                        partner_ids.add(pid)
                    elif bare == tax_tag:
                        by_partner_tax[pid] += ml.balance * tsign * -1.0
                        partner_ids.add(pid)
                        if ml.tax_line_id and ml.tax_line_id.tr_gib_kdv2_code:
                            code_override = ml.tax_line_id.tr_gib_kdv2_code.strip()

            code = code_override or DEFAULT_KDV2_WH_CODE_BY_FRACTION.get(frac, "204")
            for pid in partner_ids:
                p_base = round(max(0.0, by_partner_base[pid]), 2)
                p_tax = round(max(0.0, by_partner_tax[pid]), 2)
                if p_base <= 0 and p_tax <= 0:
                    continue
                summary_buckets[(frac, code, is_full)][0] += p_base
                summary_buckets[(frac, code, is_full)][1] += p_tax
                vendor_buckets[(pid, frac, code, is_full)][0] += p_base
                vendor_buckets[(pid, frac, code, is_full)][1] += p_tax

        for (frac, code, is_full), (base, tax) in sorted(summary_buckets.items()):
            base, tax = round(base, 2), round(tax, 2)
            vals_list.append(
                {
                    "section": "kdv2_full_wh" if is_full else "kdv2_partial_wh",
                    "code": code,
                    "description": (
                        f"Tam Tevkifatlı Alım ({code})"
                        if is_full
                        else f"Kısmi Tevkifatlı Alım (%20, {frac})"
                    ),
                    "rate": 20.0,
                    "withholding_rate": "" if is_full else frac,
                    "base_amount": base,
                    "tax_amount": tax,
                }
            )
            total_base += base
            total_vat += tax

        for (pid, frac, code, is_full), (base, tax) in sorted(vendor_buckets.items()):
            partner = self.env["res.partner"].browse(pid) if pid else self.env["res.partner"]
            vals_list.append(
                {
                    "section": "kdv2_vendor",
                    "code": code,
                    "description": partner.name or _("Unknown Vendor"),
                    "partner_id": partner.id or False,
                    "rate": 20.0,
                    "withholding_rate": "" if is_full else frac,
                    "base_amount": round(base, 2),
                    "tax_amount": round(tax, 2),
                }
            )

        totals = {
            "total_base": round(total_base, 2),
            "calculated_vat": round(total_vat, 2),
            "total_vat": round(total_vat, 2),
            "total_deductible_vat": 0.0,
            "payable_tax": round(total_vat, 2),
            "payable_stamp_tax": 0.0,
            "carried_forward_vat": 0.0,
            "monthly_deliveries": 0.0,
            "cumulative_deliveries": 0.0,
            "exempt_deliveries": 0.0,
            "has_no_declaration": not bool(summary_buckets),
        }
        return vals_list, totals

    def _compute_muhsgk(self) -> tuple[list[dict], dict]:
        lines = self._posted_lines_in_range(self.date_from, self.date_to)
        all_taxes = self.env["account.tax"].search([("company_id", "=", self.company_id.id)])
        wh_taxes = all_taxes.filtered(lambda t: t._tr_gib_is_muhsgk_withholding())
        vals_list: list[dict] = []

        summary_by_code: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        payment_rows: list[dict] = []

        if wh_taxes:
            tax_lines = lines.filtered(lambda ml: ml.tax_line_id in wh_taxes)
            # Group by (move, tax) so each bill/receipt becomes one payee line
            grouped: dict[tuple[int, int], list] = defaultdict(list)
            for tl in tax_lines:
                grouped[(tl.move_id.id, tl.tax_line_id.id)].append(tl)

            for (move_id, tax_id), tlines in sorted(grouped.items()):
                move = self.env["account.move"].browse(move_id)
                tax = self.env["account.tax"].browse(tax_id)
                code = tax._tr_gib_resolve_muhsgk_code()
                # Withholding on purchase bill credits the withholding payable account (balance < 0)
                wh_amount = round(sum(-tl.balance for tl in tlines), 2)
                base_lines = move.line_ids.filtered(lambda ml, t=tax: t in ml.tax_ids)
                gross_amount = round(sum(bl.balance for bl in base_lines), 2)
                if wh_amount <= 0 and gross_amount <= 0:
                    continue
                wh_amount = max(0.0, wh_amount)
                gross_amount = max(0.0, gross_amount)
                summary_by_code[code][0] += gross_amount
                summary_by_code[code][1] += wh_amount
                payment_rows.append(
                    {
                        "section": "muhsgk_payment",
                        "code": code,
                        "description": move.ref or move.name or tax.name,
                        "partner_id": move.partner_id.id or False,
                        "document_date": move.invoice_date or move.date,
                        "document_number": (move.ref or move.name or "")[:30],
                        "document_type": "1" if code in ("021", "022") else "4",
                        "base_amount": gross_amount,
                        "tax_amount": wh_amount,
                    }
                )

        total_base = 0.0
        total_wh = 0.0
        for code, (gross, wh) in sorted(summary_by_code.items()):
            gross, wh = round(gross, 2), round(wh, 2)
            vals_list.append(
                {
                    "section": "muhsgk_summary",
                    "code": code,
                    "description": f"Stopaj Tür Kodu {code}",
                    "base_amount": gross,
                    "tax_amount": wh,
                }
            )
            total_base += gross
            total_wh += wh
        vals_list.extend(payment_rows)

        totals = {
            "total_base": round(total_base, 2),
            "calculated_vat": round(total_wh, 2),
            "total_vat": round(total_wh, 2),
            "total_deductible_vat": 0.0,
            "payable_tax": round(total_wh, 2),
            "payable_stamp_tax": 0.0,
            "carried_forward_vat": 0.0,
            "monthly_deliveries": 0.0,
            "cumulative_deliveries": 0.0,
            "exempt_deliveries": 0.0,
            "has_no_declaration": not bool(summary_by_code),
        }
        return vals_list, totals

    def _compute_damga(self) -> tuple[list[dict], dict]:
        lines = self._posted_lines_in_range(self.date_from, self.date_to)
        all_taxes = self.env["account.tax"].search([("company_id", "=", self.company_id.id)])
        stamp_taxes = all_taxes.filtered(lambda t: t._tr_gib_is_stamp_tax())
        vals_list: list[dict] = []

        total_base = 0.0
        total_tax = 0.0
        if stamp_taxes:
            tax_lines = lines.filtered(lambda ml: ml.tax_line_id in stamp_taxes)
            grouped: dict[tuple[int, int], list] = defaultdict(list)
            for tl in tax_lines:
                grouped[(tl.move_id.id, tl.tax_line_id.id)].append(tl)

            for (move_id, tax_id), tlines in sorted(grouped.items()):
                move = self.env["account.move"].browse(move_id)
                tax = self.env["account.tax"].browse(tax_id)
                code = tax._tr_gib_resolve_damga_code()
                # Sale stamp tax has credit balance (-balance); purchase has debit (+balance).
                sign = -1.0 if tax.type_tax_use == "sale" else 1.0
                tax_amt = round(max(0.0, sum(tl.balance * sign for tl in tlines)), 2)
                base_lines = move.line_ids.filtered(lambda ml, t=tax: t in ml.tax_ids)
                base_amt = round(max(0.0, sum(bl.balance * sign for bl in base_lines)), 2)
                if tax_amt <= 0:
                    continue
                vals_list.append(
                    {
                        "section": "damga_paper",
                        "code": code,
                        "description": (move.partner_id.name or move.ref or move.name or tax.name)[
                            :100
                        ],
                        "partner_id": move.partner_id.id or False,
                        "document_date": move.invoice_date or move.date,
                        "document_number": (move.ref or move.name or "")[:20],
                        "rate": tax.amount,
                        "base_amount": base_amt,
                        "tax_amount": tax_amt,
                    }
                )
                total_base += base_amt
                total_tax += tax_amt

        totals = {
            "total_base": round(total_base, 2),
            "calculated_vat": round(total_tax, 2),
            "total_vat": round(total_tax, 2),
            "total_deductible_vat": 0.0,
            "payable_tax": round(total_tax, 2),
            "payable_stamp_tax": round(total_tax, 2),
            "carried_forward_vat": 0.0,
            "monthly_deliveries": 0.0,
            "cumulative_deliveries": 0.0,
            "exempt_deliveries": 0.0,
        }
        return vals_list, totals

    # ------------------------------------------------------------------
    # Actions: Compute, Generate/Validate XML, Confirm, Reset
    # ------------------------------------------------------------------
    def action_compute(self):
        for rec in self:
            if rec.state == "confirmed":
                raise UserError(_("Reset the declaration to draft before recomputing."))
            dispatch = {
                "kdv1": rec._compute_kdv1,
                "kdv2": rec._compute_kdv2,
                "muhsgk": rec._compute_muhsgk,
                "damga": rec._compute_damga,
            }
            line_vals, totals = dispatch[rec.declaration_type]()
            rec.line_ids.unlink()
            for seq, vals in enumerate(line_vals, 10):
                vals["declaration_id"] = rec.id
                vals["sequence"] = seq
            if line_vals:
                self.env["complete.tr.declaration.line"].create(line_vals)
            totals["state"] = "computed"
            totals["xml_file"] = False
            totals["xml_filename"] = False
            totals["xsd_valid"] = False
            totals["xsd_validation_log"] = False
            rec.write(totals)
        return True

    def _recompute_totals_from_lines(self):
        """Synchronize summary totals if lines or adjustments were edited after compute."""
        self.ensure_one()
        if self.declaration_type == "kdv1":
            std = self.line_ids.filtered(lambda ln: ln.section == "kdv1_standard")
            wh = self.line_ids.filtered(lambda ln: ln.section == "kdv1_partial_wh")
            ex = self.line_ids.filtered(lambda ln: ln.section == "kdv1_exempt")
            ded = self.line_ids.filtered(lambda ln: ln.section == "kdv1_deduction")
            total_base = round(sum(std.mapped("base_amount")) + sum(wh.mapped("base_amount")), 2)
            calc_vat = round(sum(std.mapped("tax_amount")) + sum(wh.mapped("tax_amount")), 2)
            total_vat = round(calc_vat + (self.additional_vat or 0.0), 2)
            total_ded = round(sum(ded.mapped("tax_amount")), 2)
            diff = round(total_vat - total_ded, 2)
            ex_base = round(sum(ex.mapped("base_amount")), 2)
            self.write(
                {
                    "total_base": total_base,
                    "calculated_vat": calc_vat,
                    "total_vat": total_vat,
                    "total_deductible_vat": total_ded,
                    "payable_tax": diff if diff > 0 else 0.0,
                    "carried_forward_vat": abs(diff) if diff < 0 else 0.0,
                    "exempt_deliveries": ex_base,
                    "monthly_deliveries": round(total_base + ex_base, 2),
                }
            )
        elif self.declaration_type == "kdv2":
            summary = self.line_ids.filtered(
                lambda ln: ln.section in ("kdv2_full_wh", "kdv2_partial_wh")
            )
            base = round(sum(summary.mapped("base_amount")), 2)
            tax = round(sum(summary.mapped("tax_amount")), 2)
            self.write(
                {
                    "total_base": base,
                    "calculated_vat": tax,
                    "total_vat": tax,
                    "payable_tax": tax,
                }
            )
        elif self.declaration_type == "muhsgk":
            summary = self.line_ids.filtered(lambda ln: ln.section == "muhsgk_summary")
            base = round(sum(summary.mapped("base_amount")), 2)
            tax = round(sum(summary.mapped("tax_amount")), 2)
            self.write(
                {
                    "total_base": base,
                    "calculated_vat": tax,
                    "total_vat": tax,
                    "payable_tax": tax,
                }
            )
        elif self.declaration_type == "damga":
            papers = self.line_ids.filtered(lambda ln: ln.section == "damga_paper")
            base = round(sum(papers.mapped("base_amount")), 2)
            tax = round(sum(papers.mapped("tax_amount")), 2)
            self.write(
                {
                    "total_base": base,
                    "calculated_vat": tax,
                    "total_vat": tax,
                    "payable_tax": tax,
                    "payable_stamp_tax": tax,
                }
            )

    def _build_xml_bytes(self) -> bytes:
        self.ensure_one()
        vd_kodu = self._check_company_gib_ready()
        preparer = self.company_id.tr_gib_preparer_partner_id or self.company_id.partner_id
        header = {
            "vd_kodu": vd_kodu,
            "period_type": self.period_type,
            "year": self.year,
            "month": int(self.month),
            "mukellef": self.company_id._tr_gib_identity_dict(self.company_id.partner_id),
            "hsv": self.company_id._tr_gib_identity_dict(preparer),
            "hsv_sifat": self.company_id.tr_gib_hsv_sifat or "mukellef",
            "duzenleyen": self.company_id._tr_gib_identity_dict(preparer),
        }

        if self.declaration_type == "kdv1":
            payload = {
                "standard_lines": [
                    {
                        "code": ln.code,
                        "base": ln.base_amount,
                        "rate": ln.rate,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv1_standard")
                ],
                "partial_wh_lines": [
                    {
                        "code": ln.code,
                        "base": ln.base_amount,
                        "rate": ln.rate,
                        "wh_rate": ln.withholding_rate,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv1_partial_wh")
                ],
                "exempt_lines": [
                    {"code": ln.code, "base": ln.base_amount, "tax": ln.tax_amount}
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv1_exempt")
                ],
                "deduction_lines": [
                    {"code": ln.code, "tax": ln.tax_amount}
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv1_deduction")
                ],
                "deduction_od_lines": [
                    {
                        "code": ln.code,
                        "rate": ln.rate,
                        "base": ln.base_amount,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv1_deduction_od")
                ],
                "total_base": self.total_base,
                "calculated_vat": self.calculated_vat,
                "additional_vat": self.additional_vat,
                "total_vat": self.total_vat,
                "payable_vat": self.payable_tax,
                "carried_forward_vat": self.carried_forward_vat,
                "monthly_deliveries": self.monthly_deliveries,
                "cumulative_deliveries": max(self.cumulative_deliveries, self.monthly_deliveries),
                "credit_card_sales": self.credit_card_sales,
            }
            return build_kdv1_xml(header, payload)

        if self.declaration_type == "kdv2":
            vendor_rows = []
            for ln in self.line_ids.filtered(lambda x: x.section == "kdv2_vendor"):
                partner = ln.partner_id
                vkn, tckn = extract_tr_tax_ids(partner.vat if partner else "")
                soyadi, adi = split_ebyn_title(partner.name if partner else ln.description)
                vendor_rows.append(
                    {
                        "code": ln.code,
                        "soyadi": soyadi,
                        "adi": adi,
                        "vkn": vkn,
                        "tckn": tckn,
                        "base": ln.base_amount,
                        "rate": ln.rate,
                        "wh_rate": ln.withholding_rate,
                        "tax": ln.tax_amount,
                        "odeme_turu": "102",
                    }
                )
            payload = {
                "has_no_declaration": self.has_no_declaration,
                "full_wh_lines": [
                    {
                        "code": ln.code,
                        "base": ln.base_amount,
                        "rate": ln.rate,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv2_full_wh")
                ],
                "partial_wh_lines": [
                    {
                        "code": ln.code,
                        "base": ln.base_amount,
                        "rate": ln.rate,
                        "wh_rate": ln.withholding_rate,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "kdv2_partial_wh")
                ],
                "vendor_lines": vendor_rows,
                "total_base": self.total_base,
                "calculated_vat": self.calculated_vat,
                "payable_vat": self.payable_tax,
            }
            return build_kdv2_xml(header, payload)

        if self.declaration_type == "muhsgk":
            payment_rows = []
            for ln in self.line_ids.filtered(lambda x: x.section == "muhsgk_payment"):
                partner = ln.partner_id
                vkn, tckn = extract_tr_tax_ids(partner.vat if partner else "")
                soyadi, adi = split_ebyn_title(partner.name if partner else ln.description)
                addr_parts = [
                    p
                    for p in (
                        partner.street if partner else "",
                        partner.city if partner else "",
                    )
                    if p
                ]
                adres = ", ".join(addr_parts) or "Turkiye"
                payment_rows.append(
                    {
                        "code": ln.code,
                        "soyadi": soyadi,
                        "adi": adi,
                        "adres": adres,
                        "vkn": vkn,
                        "tckn": tckn,
                        "base": ln.base_amount,
                        "tax": ln.tax_amount,
                        "doc_type": ln.document_type or "4",
                        "doc_date": (
                            ln.document_date.strftime("%Y%m%d") if ln.document_date else ""
                        ),
                        "doc_number": ln.document_number or "",
                    }
                )
            payload = {
                "sube_no": self.company_id.tr_gib_sube_no or "1",
                "has_no_declaration": self.has_no_declaration,
                "summary_lines": [
                    {"code": ln.code, "base": ln.base_amount, "tax": ln.tax_amount}
                    for ln in self.line_ids.filtered(lambda x: x.section == "muhsgk_summary")
                ],
                "payment_lines": payment_rows,
                "total_base": self.total_base,
                "total_withholding": self.calculated_vat,
                "payable_tax": self.payable_tax,
                "payable_stamp_tax": self.payable_stamp_tax,
            }
            return build_muhsgk_xml(header, payload)

        if self.declaration_type == "damga":
            payload = {
                "paper_lines": [
                    {
                        "code": ln.code,
                        "description": ln.description or "",
                        "doc_date": (ln.document_date or self.date_to).strftime("%Y%m%d"),
                        "doc_number": ln.document_number or "",
                        "base": ln.base_amount,
                        "tax": ln.tax_amount,
                    }
                    for ln in self.line_ids.filtered(lambda x: x.section == "damga_paper")
                ],
                "total_base": self.total_base,
                "total_tax": self.payable_stamp_tax or self.payable_tax,
            }
            return build_damga_xml(header, payload)

        raise UserError(_("Unsupported declaration type: %s", self.declaration_type))

    def action_generate_xml(self):
        for rec in self:
            if rec.state == "draft":
                rec.action_compute()
            else:
                rec._recompute_totals_from_lines()
            xml_bytes = rec._build_xml_bytes()
            is_valid, log = validate_gib_xml(rec.declaration_type, xml_bytes)
            vkn, tckn = extract_tr_tax_ids(rec.company_id.vat)
            tax_id = vkn or tckn or "0000000000"
            kod_ver = SCHEMA_META[rec.declaration_type][0]
            filename = f"{kod_ver}_{rec.year}_{int(rec.month):02d}_{tax_id}.xml"
            rec.sudo().write(
                {
                    "xml_file": BinaryBytes(xml_bytes, filename=filename),
                    "xml_filename": filename,
                    "xsd_valid": is_valid,
                    "xsd_validation_log": log,
                }
            )
        return True

    def action_confirm(self):
        for rec in self:
            if rec.state == "confirmed":
                continue
            dup = self.search(
                [
                    ("id", "!=", rec.id),
                    ("company_id", "=", rec.company_id.id),
                    ("declaration_type", "=", rec.declaration_type),
                    ("period_type", "=", rec.period_type),
                    ("year", "=", rec.year),
                    ("month", "=", rec.month),
                    ("state", "=", "confirmed"),
                ],
                limit=1,
            )
            if dup:
                raise UserError(
                    _("A confirmed declaration already exists for this period: %s", dup.name)
                )
            rec.action_generate_xml()
            if not rec.xsd_valid:
                raise UserError(
                    _(
                        "Cannot confirm declaration because GİB XSD validation failed:\n%s",
                        rec.xsd_validation_log,
                    )
                )
            rec.sudo().write({"state": "confirmed"})
        return True

    def action_reset_to_draft(self):
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                _("Only an Accounting Administrator can reset a confirmed declaration.")
            )
        for rec in self:
            rec.sudo().write(
                {
                    "state": "draft",
                    "xml_file": False,
                    "xml_filename": False,
                    "xsd_valid": False,
                    "xsd_validation_log": False,
                }
            )
        return True


class CompleteTrDeclarationLine(models.Model):
    _name = "complete.tr.declaration.line"
    _description = "Türkiye Tax Declaration Line"
    _order = "section, sequence, id"

    declaration_id = fields.Many2one(
        comodel_name="complete.tr.declaration",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="declaration_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        related="declaration_id.currency_id",
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(default=10)
    section = fields.Selection(selection=LINE_SECTIONS, required=True)
    code = fields.Char(string="GİB Code", size=16)
    description = fields.Char(string="Description")
    partner_id = fields.Many2one(comodel_name="res.partner", string="Partner")
    rate = fields.Float(string="Rate (%)", digits=(5, 3))
    withholding_rate = fields.Char(string="Withholding Fraction", size=10)
    document_date = fields.Date(string="Document Date")
    document_number = fields.Char(string="Document No", size=30)
    document_type = fields.Selection(selection=MUHSGK_DOC_TYPES, string="Document Type")
    base_amount = fields.Monetary(string="Base / Gross Amount", currency_field="currency_id")
    tax_amount = fields.Monetary(string="Tax Amount", currency_field="currency_id")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            decl_ids = {v.get("declaration_id") for v in vals_list if v.get("declaration_id")}
            if decl_ids and self.env["complete.tr.declaration"].browse(decl_ids).filtered(
                lambda d: d.state == "confirmed"
            ):
                raise UserError(_("Cannot add lines to a confirmed declaration."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and any(ln.declaration_id.state == "confirmed" for ln in self):
            raise UserError(_("Cannot edit lines of a confirmed declaration."))
        return super().write(vals)

    def unlink(self):
        if not self.env.su and any(ln.declaration_id.state == "confirmed" for ln in self):
            raise UserError(_("Cannot delete lines of a confirmed declaration."))
        return super().unlink()
