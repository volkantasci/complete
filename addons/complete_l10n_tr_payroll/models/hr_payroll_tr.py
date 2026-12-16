# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .tr_payroll_engine import compute_tr_monthly_payroll, compute_tr_severance


class _TrPayrollNamespace:
    """Read-only attribute container exposed to Türkiye salary rule formulas."""

    def __init__(self, **values):
        self.__dict__.update(values)


class HrVersionTr(models.Model):
    _inherit = "hr.version"

    tr_worker_type = fields.Selection(
        selection=[
            ("normal", "Standard Employee (4/a - 01)"),
            ("retired", "Retired Employee (SGDP - 02)"),
        ],
        string="SGK Worker Type",
        default="normal",
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_disability_degree = fields.Selection(
        selection=[
            ("none", "None"),
            ("1", "1st Degree (GVK m.31)"),
            ("2", "2nd Degree (GVK m.31)"),
            ("3", "3rd Degree (GVK m.31)"),
        ],
        string="Disability Tax Relief",
        default="none",
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_apply_5510_incentive = fields.Boolean(
        string="5510 Treasury Incentive",
        default=True,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_bes_enrolled = fields.Boolean(
        string="BES Auto-Enrollment (%3)",
        default=False,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_muhsgk_code = fields.Selection(
        selection=[
            ("011", "011 - Minimum Wage"),
            ("012", "012 - Other Wages"),
        ],
        string="MUHSGK Payment Code",
        default="012",
        groups="hr_payroll.group_hr_payroll_user",
    )


class HrEmployeeTr(models.Model):
    _inherit = "hr.employee"

    tr_worker_type = fields.Selection(
        related="version_id.tr_worker_type",
        readonly=False,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_disability_degree = fields.Selection(
        related="version_id.tr_disability_degree",
        readonly=False,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_apply_5510_incentive = fields.Boolean(
        related="version_id.tr_apply_5510_incentive",
        readonly=False,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_bes_enrolled = fields.Boolean(
        related="version_id.tr_bes_enrolled",
        readonly=False,
        groups="hr_payroll.group_hr_payroll_user",
    )
    tr_muhsgk_code = fields.Selection(
        related="version_id.tr_muhsgk_code",
        readonly=False,
        groups="hr_payroll.group_hr_payroll_user",
    )


class HrPayslipTr(models.Model):
    _inherit = "hr.payslip"

    tr_sgk_days = fields.Integer(string="SGK Prime Days", default=30)
    tr_prior_cum_gv_base = fields.Float(
        string="Prior Cumulative GV Base (TRY)",
        compute="_compute_tr_prior_cum_gv_base",
        store=True,
        readonly=False,
        digits=(16, 2),
    )
    tr_gv_base_month = fields.Float(
        string="Monthly GV Base (TRY)",
        compute="_compute_tr_summary_fields",
        store=True,
        digits=(16, 2),
    )
    tr_cum_gv_base_after = fields.Float(
        string="Cumulative GV Base After (TRY)",
        compute="_compute_tr_summary_fields",
        store=True,
        digits=(16, 2),
    )
    tr_sgk_base = fields.Float(
        string="SGK PEK Base (TRY)",
        compute="_compute_tr_summary_fields",
        store=True,
        digits=(16, 2),
    )

    @api.depends("employee_id", "date_from", "company_id")
    def _compute_tr_prior_cum_gv_base(self):
        for slip in self:
            if not slip.employee_id or not slip.date_from:
                slip.tr_prior_cum_gv_base = 0.0
                continue
            year_start = date(slip.date_from.year, 1, 1)
            domain = [
                ("employee_id", "=", slip.employee_id.id),
                ("company_id", "=", slip.company_id.id),
                ("state", "in", ("draft", "validated", "paid")),
                ("date_from", ">=", year_start),
                ("date_from", "<", slip.date_from),
                ("credit_note", "=", False),
                ("compute_date", "!=", False),
            ]
            if slip.id and isinstance(slip.id, int):
                domain.append(("id", "!=", slip.id))
            prior_slips = self.search(domain)
            if prior_slips:
                slip.tr_prior_cum_gv_base = round(
                    sum(prior_slips.mapped("tr_gv_base_month")), 2
                )
            elif not slip.tr_prior_cum_gv_base:
                slip.tr_prior_cum_gv_base = 0.0

    @api.depends("line_ids.total", "line_ids.code", "tr_prior_cum_gv_base")
    def _compute_tr_summary_fields(self):
        for slip in self:
            by_code = {line.code: line.total for line in slip.line_ids}
            slip.tr_gv_base_month = round(by_code.get("TR_GV_MATRAH", 0.0), 2)
            slip.tr_sgk_base = round(by_code.get("TR_SGK_MATRAH", 0.0), 2)
            slip.tr_cum_gv_base_after = round(
                slip.tr_prior_cum_gv_base + slip.tr_gv_base_month, 2
            )

    def _tr_payroll_breakdown(self) -> dict[str, float]:
        """Calculate Türkiye statutory figures for this payslip."""
        self.ensure_one()
        year = self.date_from.year if self.date_from else fields.Date.today().year
        month_idx = self.date_from.month if self.date_from else fields.Date.today().month
        param = self.env["complete.tr.payroll.parameter"].get_for_year(
            year, company_id=self.company_id.id
        )
        config = param.to_engine_config()
        contract = self.version_id
        gross = contract.wage if contract else 0.0
        extra_gross = sum(
            inp.amount for inp in self.input_line_ids if inp.code in ("TR_BONUS", "TR_OVERTIME")
        )
        total_gross = gross + extra_gross
        return compute_tr_monthly_payroll(
            config=config,
            gross_wage=total_gross,
            prior_cum_gv_base=self.tr_prior_cum_gv_base,
            month_index=month_idx,
            days_worked=self.tr_sgk_days or 30,
            worker_type=contract.tr_worker_type if contract else "normal",
            disability_degree=contract.tr_disability_degree if contract else "none",
            apply_5510_incentive=contract.tr_apply_5510_incentive if contract else True,
            bes_enrolled=contract.tr_bes_enrolled if contract else False,
        )

    def compute_sheet(self):
        self._compute_tr_prior_cum_gv_base()
        return super().compute_sheet()

    def _get_localdict(self, work_entries=None):
        self._compute_tr_prior_cum_gv_base()
        localdict = super()._get_localdict(work_entries=work_entries)
        localdict["payroll"] = _TrPayrollNamespace(
            tr=_TrPayrollNamespace(**self._tr_payroll_breakdown())
        )
        return localdict

    def compute_tr_severance_preview(
        self,
        start_date: date,
        end_date: date,
        gross_monthly_package: float | None = None,
        include_notice_pay: bool = True,
    ) -> dict[str, float | int]:
        """Compute Kıdem & İhbar severance preview for this employee/payslip."""
        self.ensure_one()
        param = self.env["complete.tr.payroll.parameter"].get_for_year(
            end_date.year, company_id=self.company_id.id
        )
        pkg = gross_monthly_package if gross_monthly_package is not None else (
            self.version_id.wage if self.version_id else 0.0
        )
        return compute_tr_severance(
            config=param.to_engine_config(),
            start_date=start_date,
            end_date=end_date,
            gross_monthly_package=pkg,
            prior_cum_gv_base=self.tr_cum_gv_base_after or self.tr_prior_cum_gv_base,
            include_notice_pay=include_notice_pay,
        )


class HrPayslipRunTr(models.Model):
    _inherit = "hr.payslip.run"

    tr_declaration_id = fields.Many2one(
        comodel_name="complete.tr.declaration",
        string="MUHSGK Declaration",
        readonly=True,
        copy=False,
    )

    def action_populate_muhsgk_declaration(self):
        """Aggregate Türkiye payslips in this batch into a MUHSGK declaration."""
        self.ensure_one()
        slips = self.slip_ids.filtered(
            lambda s: not s.credit_note
            and (
                s.state in ("validated", "paid")
                or (
                    s.state == "draft"
                    and any(line.code == "TR_BRUT" for line in s.line_ids)
                )
            )
        )
        if not slips:
            raise UserError(
                self.env._(
                    "No validated or computed payslips found in batch '%s'.", self.name
                )
            )
        ref_date = self.date_start or fields.Date.today()
        period_month = str(ref_date.month)
        year = ref_date.year

        by_code = {}
        total_dv = 0.0
        total_sgk_base = 0.0
        for slip in slips:
            lines = {ln.code: ln.total for ln in slip.line_ids}
            gross = lines.get("TR_BRUT", 0.0)
            gv_payable = abs(lines.get("TR_GV_ODENECEK", 0.0))
            dv_payable = abs(lines.get("TR_DV_ODENECEK", 0.0))
            total_sgk_base += lines.get("TR_SGK_MATRAH", 0.0)
            code = slip.version_id.tr_muhsgk_code if slip.version_id else "012"
            bucket = by_code.setdefault(code, {"base": 0.0, "tax": 0.0, "count": 0})
            bucket["base"] += gross
            bucket["tax"] += gv_payable
            bucket["count"] += 1
            total_dv += dv_payable

        decl_lines = []
        seq = 10
        code_labels = {
            "011": self.env._("011 - Minimum Wage Payments (Payroll)"),
            "012": self.env._("012 - Other Wage Payments (Payroll)"),
        }
        for code, data in sorted(by_code.items()):
            decl_lines.append(
                Command.create(
                    {
                        "sequence": seq,
                        "section": "muhsgk_summary",
                        "code": code,
                        "description": self.env._(
                            "%(label)s (%(count)s employees)",
                            label=code_labels.get(code, code),
                            count=data["count"],
                        ),
                        "base_amount": round(data["base"], 2),
                        "tax_amount": round(data["tax"], 2),
                    }
                )
            )
            seq += 10

        Declaration = self.env["complete.tr.declaration"]
        notes = self.env._(
            "Populated from Payroll Batch '%(batch)s' (%(count)s payslips, "
            "SGK PEK total: %(pek).2f TRY, Payroll Stamp Tax: %(dv).2f TRY).",
            batch=self.name,
            count=len(slips),
            pek=total_sgk_base,
            dv=total_dv,
        )
        if self.tr_declaration_id and self.tr_declaration_id.state != "confirmed":
            declaration = self.tr_declaration_id
            declaration.write(
                {
                    "line_ids": [Command.clear(), *decl_lines],
                    "notes": notes,
                    "has_no_declaration": False,
                }
            )
        else:
            declaration = Declaration.create(
                {
                    "declaration_type": "muhsgk",
                    "company_id": self.company_id.id,
                    "year": year,
                    "period_type": "aylik",
                    "month": period_month,
                    "line_ids": decl_lines,
                    "has_no_declaration": False,
                    "notes": notes,
                }
            )
            self.tr_declaration_id = declaration.id
        declaration._recompute_totals_from_lines()
        declaration.write(
            {
                "state": "computed",
                "payable_stamp_tax": round(total_dv, 2),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("MUHSGK Declaration"),
            "res_model": "complete.tr.declaration",
            "res_id": declaration.id,
            "view_mode": "form",
        }
