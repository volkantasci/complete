# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError

from .tr_payroll_engine import TaxBracket, TrPayrollConfig


class CompleteTrPayrollParameter(models.Model):
    _name = "complete.tr.payroll.parameter"
    _description = "Türkiye Statutory Payroll Parameters"
    _order = "year desc, id desc"

    name = fields.Char(required=True)
    year = fields.Integer(string="Calendar Year", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        help="Leave blank to apply as a shared default across companies.",
    )
    min_wage_gross = fields.Float(
        string="Gross Minimum Wage (TRY)", required=True, digits=(16, 2)
    )
    sgk_ceiling_multiplier = fields.Float(
        string="SGK Ceiling Multiplier", default=7.5, required=True
    )
    sgk_ceiling = fields.Float(
        string="SGK Monthly Ceiling (TRY)",
        compute="_compute_sgk_ceiling",
        digits=(16, 2),
    )
    sgk_employee_rate = fields.Float(string="SGK Employee (%)", default=14.0, required=True)
    unemployment_employee_rate = fields.Float(
        string="Unemployment Employee (%)", default=1.0, required=True
    )
    sgk_employer_rate = fields.Float(string="SGK Employer (%)", default=20.75, required=True)
    unemployment_employer_rate = fields.Float(
        string="Unemployment Employer (%)", default=2.0, required=True
    )
    sgk_incentive_5510_rate = fields.Float(
        string="5510 Treasury Incentive (%)", default=4.0, required=True
    )
    sgdp_employee_rate = fields.Float(string="SGDP Retired Employee (%)", default=7.5)
    sgdp_employer_rate = fields.Float(string="SGDP Retired Employer (%)", default=24.75)
    stamp_tax_rate = fields.Float(
        string="Stamp Tax Rate", default=0.00759, digits=(10, 6), required=True
    )
    bes_rate = fields.Float(string="BES Auto-Enrollment (%)", default=3.0)
    disability_deduction_1 = fields.Float(
        string="1st Degree Disability Deduction (TRY)", digits=(16, 2), default=9900.0
    )
    disability_deduction_2 = fields.Float(
        string="2nd Degree Disability Deduction (TRY)", digits=(16, 2), default=5700.0
    )
    disability_deduction_3 = fields.Float(
        string="3rd Degree Disability Deduction (TRY)", digits=(16, 2), default=2400.0
    )
    severance_ceiling = fields.Float(
        string="Severance Ceiling (TRY)", digits=(16, 2), default=46655.43
    )
    bracket_ids = fields.One2many(
        comodel_name="complete.tr.tax.bracket",
        inverse_name="parameter_id",
        string="Income Tax Brackets (GVK m.103)",
    )

    @api.depends("min_wage_gross", "sgk_ceiling_multiplier")
    def _compute_sgk_ceiling(self):
        for rec in self:
            rec.sgk_ceiling = round(rec.min_wage_gross * rec.sgk_ceiling_multiplier, 2)

    @api.model
    def get_for_year(self, year: int, company_id: int | None = None):
        """Return the best matching statutory parameter record for a calendar year."""
        candidates = self.search(
            [
                ("year", "=", year),
                "|",
                ("company_id", "=", company_id or False),
                ("company_id", "=", False),
            ],
            order="company_id desc, id desc",
            limit=1,
        )
        if not candidates:
            candidates = self.search(
                ["|", ("company_id", "=", company_id or False), ("company_id", "=", False)],
                order="year desc, company_id desc, id desc",
                limit=1,
            )
        if not candidates:
            raise UserError(
                self.env._("No Türkiye Payroll Parameter table found for year %s.", year)
            )
        return candidates

    def to_engine_config(self) -> TrPayrollConfig:
        self.ensure_one()
        ordered = self.bracket_ids.sorted(key=lambda b: (b.sequence, b.id))
        brackets = tuple(
            TaxBracket(
                upper_limit=Decimal(str(b.upper_limit)) if b.upper_limit > 0 else None,
                rate_pct=Decimal(str(b.rate_pct)),
            )
            for b in ordered
        )
        return TrPayrollConfig(
            min_wage_gross=Decimal(str(self.min_wage_gross)),
            sgk_ceiling_multiplier=Decimal(str(self.sgk_ceiling_multiplier)),
            sgk_employee_rate=Decimal(str(self.sgk_employee_rate)),
            unemployment_employee_rate=Decimal(str(self.unemployment_employee_rate)),
            sgk_employer_rate=Decimal(str(self.sgk_employer_rate)),
            unemployment_employer_rate=Decimal(str(self.unemployment_employer_rate)),
            sgk_incentive_5510_rate=Decimal(str(self.sgk_incentive_5510_rate)),
            sgdp_employee_rate=Decimal(str(self.sgdp_employee_rate)),
            sgdp_employer_rate=Decimal(str(self.sgdp_employer_rate)),
            stamp_tax_rate=Decimal(str(self.stamp_tax_rate)),
            bes_rate=Decimal(str(self.bes_rate)),
            disability_deduction_1=Decimal(str(self.disability_deduction_1)),
            disability_deduction_2=Decimal(str(self.disability_deduction_2)),
            disability_deduction_3=Decimal(str(self.disability_deduction_3)),
            severance_ceiling=Decimal(str(self.severance_ceiling)),
            brackets=brackets,
        )


class CompleteTrTaxBracket(models.Model):
    _name = "complete.tr.tax.bracket"
    _description = "Türkiye Progressive Income Tax Bracket"
    _order = "sequence, id"

    parameter_id = fields.Many2one(
        comodel_name="complete.tr.payroll.parameter",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    upper_limit = fields.Float(
        string="Upper Cumulative Limit (0 = Unlimited)",
        digits=(16, 2),
        default=0.0,
    )
    rate_pct = fields.Float(string="Tax Rate (%)", required=True)
