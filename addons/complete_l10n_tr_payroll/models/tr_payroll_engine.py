# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Pure deterministic Türkiye statutory payroll and severance calculator.

Implements:
- 5510 sayılı SGK Kanunu (m.82 taban/tavan, işçi/işveren/SGDP/5510 teşvik)
- 193 sayılı Gelir Vergisi Kanunu (m.103 kümülatif artan oranlı tarife, m.31 engellilik indirimi)
- 7349 sayılı Kanun (asgari ücret gelir vergisi ve damga vergisi istisnası)
- 488 sayılı Damga Vergisi Kanunu (‰7.59)
- 4632 sayılı Kanun (BES otomatik katılım %3)
- 1475 sayılı İş Kanunu m.14 (kıdem tazminatı ve tavan kontrolü)
- 4857 sayılı İş Kanunu m.17 (ihbar tazminatı süreleri ve kesintileri)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

TWOPLACES = Decimal("0.01")


def q2(value: Decimal | float | int) -> Decimal:
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TaxBracket:
    upper_limit: Decimal | None  # None means unbounded top bracket
    rate_pct: Decimal


@dataclass(frozen=True)
class TrPayrollConfig:
    min_wage_gross: Decimal
    sgk_ceiling_multiplier: Decimal
    sgk_employee_rate: Decimal
    unemployment_employee_rate: Decimal
    sgk_employer_rate: Decimal
    unemployment_employer_rate: Decimal
    sgk_incentive_5510_rate: Decimal
    sgdp_employee_rate: Decimal
    sgdp_employer_rate: Decimal
    stamp_tax_rate: Decimal
    bes_rate: Decimal
    disability_deduction_1: Decimal
    disability_deduction_2: Decimal
    disability_deduction_3: Decimal
    severance_ceiling: Decimal
    brackets: tuple[TaxBracket, ...]

    @property
    def sgk_ceiling(self) -> Decimal:
        return q2(self.min_wage_gross * self.sgk_ceiling_multiplier)

    @property
    def min_wage_monthly_gv_base(self) -> Decimal:
        # GVK 319 Seri No.lu Tebliğ: normal single minimum-wage monthly tax base (85%)
        sgk = q2(self.min_wage_gross * self.sgk_employee_rate / Decimal("100"))
        unemp = q2(self.min_wage_gross * self.unemployment_employee_rate / Decimal("100"))
        return max(Decimal("0.00"), q2(self.min_wage_gross - sgk - unemp))


def compute_cumulative_income_tax(
    cumulative_base: Decimal,
    brackets: tuple[TaxBracket, ...],
) -> Decimal:
    """Compute total annual income tax for a given cumulative tax base."""
    if cumulative_base <= 0:
        return Decimal("0.00")
    total_tax = Decimal("0.00")
    lower = Decimal("0.00")
    for bracket in brackets:
        if cumulative_base <= lower:
            break
        if bracket.upper_limit is None:
            taxable_slice = cumulative_base - lower
        else:
            taxable_slice = min(cumulative_base, bracket.upper_limit) - lower
            lower = bracket.upper_limit
        if taxable_slice > 0:
            total_tax += taxable_slice * (bracket.rate_pct / Decimal("100"))
    return q2(total_tax)


def compute_marginal_income_tax(
    prior_cum_base: Decimal,
    current_base: Decimal,
    brackets: tuple[TaxBracket, ...],
) -> Decimal:
    """Compute marginal tax for current_base added on top of prior_cum_base."""
    if current_base <= 0:
        return Decimal("0.00")
    before = compute_cumulative_income_tax(max(Decimal("0.00"), prior_cum_base), brackets)
    after = compute_cumulative_income_tax(
        max(Decimal("0.00"), prior_cum_base) + current_base, brackets
    )
    return max(Decimal("0.00"), q2(after - before))


def compute_tr_monthly_payroll(
    *,
    config: TrPayrollConfig,
    gross_wage: Decimal | float,
    prior_cum_gv_base: Decimal | float = 0,
    month_index: int = 1,
    days_worked: int = 30,
    worker_type: str = "normal",
    disability_degree: str = "none",
    apply_5510_incentive: bool = True,
    bes_enrolled: bool = False,
) -> dict[str, float]:
    """Compute a complete monthly Türkiye statutory payslip breakdown."""
    gross = q2(gross_wage)
    prior_cum = q2(prior_cum_gv_base)
    days = max(0, min(30, int(days_worked)))

    if gross <= 0 or days == 0:
        return {
            "gross": 0.0,
            "sgk_base": 0.0,
            "sgk_employee": 0.0,
            "unemp_employee": 0.0,
            "disability_deduction": 0.0,
            "gv_base": 0.0,
            "cum_gv_base_after": float(prior_cum),
            "gv_computed": 0.0,
            "gv_exemption": 0.0,
            "gv_payable": 0.0,
            "dv_computed": 0.0,
            "dv_exemption": 0.0,
            "dv_payable": 0.0,
            "bes_deduction": 0.0,
            "net_wage": 0.0,
            "sgk_employer": 0.0,
            "unemp_employer": 0.0,
            "sgk_incentive": 0.0,
            "total_employer_cost": 0.0,
        }

    # 5510 m.82 daily floor/ceiling scaled by SGK prime days (max 30/month)
    ratio = Decimal(days) / Decimal("30")
    period_floor = q2(config.min_wage_gross * ratio)
    period_ceiling = q2(config.sgk_ceiling * ratio)
    sgk_base = min(max(gross, period_floor), period_ceiling)

    if worker_type == "retired":
        sgk_employee = q2(sgk_base * config.sgdp_employee_rate / Decimal("100"))
        unemp_employee = Decimal("0.00")
        sgk_employer = q2(sgk_base * config.sgdp_employer_rate / Decimal("100"))
        unemp_employer = Decimal("0.00")
        sgk_incentive = Decimal("0.00")
    else:
        sgk_employee = q2(sgk_base * config.sgk_employee_rate / Decimal("100"))
        unemp_employee = q2(sgk_base * config.unemployment_employee_rate / Decimal("100"))
        sgk_employer = q2(sgk_base * config.sgk_employer_rate / Decimal("100"))
        unemp_employer = q2(sgk_base * config.unemployment_employer_rate / Decimal("100"))
        sgk_incentive = (
            q2(sgk_base * config.sgk_incentive_5510_rate / Decimal("100"))
            if apply_5510_incentive
            else Decimal("0.00")
        )

    disability_map = {
        "1": config.disability_deduction_1,
        "2": config.disability_deduction_2,
        "3": config.disability_deduction_3,
    }
    disability_deduction = q2(disability_map.get(disability_degree, Decimal("0.00")))

    gv_base = max(Decimal("0.00"), q2(gross - sgk_employee - unemp_employee - disability_deduction))
    gv_computed = compute_marginal_income_tax(prior_cum, gv_base, config.brackets)

    # 7349 sayılı Kanun: minimum-wage income tax exemption based on cumulative min-wage base
    clamped_month = max(1, min(12, int(month_index)))
    mw_month_base = config.min_wage_monthly_gv_base
    mw_prior_cum = q2(mw_month_base * Decimal(clamped_month - 1))
    mw_tax_cap = compute_marginal_income_tax(mw_prior_cum, mw_month_base, config.brackets)
    gv_exemption = min(gv_computed, mw_tax_cap)
    gv_payable = max(Decimal("0.00"), q2(gv_computed - gv_exemption))

    # 488 sayılı Kanun & 7349 exemption: stamp tax
    dv_computed = q2(gross * config.stamp_tax_rate)
    mw_dv_cap = q2(config.min_wage_gross * config.stamp_tax_rate)
    dv_exemption = min(dv_computed, mw_dv_cap)
    dv_payable = max(Decimal("0.00"), q2(dv_computed - dv_exemption))

    # 4632 sayılı Kanun: optional BES %3 on SGK base
    bes_deduction = (
        q2(sgk_base * config.bes_rate / Decimal("100")) if bes_enrolled else Decimal("0.00")
    )

    net_wage = q2(gross - sgk_employee - unemp_employee - gv_payable - dv_payable - bes_deduction)
    total_employer_cost = q2(gross + sgk_employer - sgk_incentive + unemp_employer)

    return {
        "gross": float(gross),
        "sgk_base": float(sgk_base),
        "sgk_employee": float(sgk_employee),
        "unemp_employee": float(unemp_employee),
        "disability_deduction": float(disability_deduction),
        "gv_base": float(gv_base),
        "cum_gv_base_after": float(q2(prior_cum + gv_base)),
        "gv_computed": float(gv_computed),
        "gv_exemption": float(gv_exemption),
        "gv_payable": float(gv_payable),
        "dv_computed": float(dv_computed),
        "dv_exemption": float(dv_exemption),
        "dv_payable": float(dv_payable),
        "bes_deduction": float(bes_deduction),
        "net_wage": float(net_wage),
        "sgk_employer": float(sgk_employer),
        "unemp_employer": float(unemp_employer),
        "sgk_incentive": float(sgk_incentive),
        "total_employer_cost": float(total_employer_cost),
    }


def compute_tr_severance(
    *,
    config: TrPayrollConfig,
    start_date: date,
    end_date: date,
    gross_monthly_package: Decimal | float,
    prior_cum_gv_base: Decimal | float = 0,
    include_notice_pay: bool = True,
) -> dict[str, float | int]:
    """Compute Turkish Kıdem (1475 m.14) and İhbar (4857 m.17) severance pay."""
    total_days = max(0, (end_date - start_date).days)
    gross_pkg = q2(gross_monthly_package)
    prior_cum = q2(prior_cum_gv_base)

    # Kıdem Tazminatı: requires at least 1 full year (365 days), capped at statutory ceiling
    if total_days >= 365:
        capped_base = min(gross_pkg, config.severance_ceiling)
        kidem_gross = q2(capped_base * Decimal(total_days) / Decimal("365"))
    else:
        capped_base = Decimal("0.00")
        kidem_gross = Decimal("0.00")
    # GVK m.25/7: Kıdem is income-tax exempt; only stamp tax applies
    kidem_stamp_tax = q2(kidem_gross * config.stamp_tax_rate)
    kidem_net = q2(kidem_gross - kidem_stamp_tax)

    # İhbar Tazminatı (4857 m.17): 2/4/6/8 weeks based on seniority
    if total_days < 180:
        notice_days = 14
    elif total_days < 540:
        notice_days = 28
    elif total_days < 1095:
        notice_days = 42
    else:
        notice_days = 56

    if include_notice_pay and gross_pkg > 0:
        ihbar_gross = q2(gross_pkg * Decimal(notice_days) / Decimal("30"))
        ihbar_gv = compute_marginal_income_tax(prior_cum, ihbar_gross, config.brackets)
        ihbar_stamp_tax = q2(ihbar_gross * config.stamp_tax_rate)
        ihbar_net = q2(ihbar_gross - ihbar_gv - ihbar_stamp_tax)
    else:
        ihbar_gross = Decimal("0.00")
        ihbar_gv = Decimal("0.00")
        ihbar_stamp_tax = Decimal("0.00")
        ihbar_net = Decimal("0.00")

    return {
        "service_days": total_days,
        "kidem_capped_base": float(capped_base),
        "kidem_gross": float(kidem_gross),
        "kidem_stamp_tax": float(kidem_stamp_tax),
        "kidem_net": float(kidem_net),
        "notice_days": notice_days,
        "ihbar_gross": float(ihbar_gross),
        "ihbar_income_tax": float(ihbar_gv),
        "ihbar_stamp_tax": float(ihbar_stamp_tax),
        "ihbar_net": float(ihbar_net),
        "total_net_payout": float(q2(kidem_net + ihbar_net)),
    }
