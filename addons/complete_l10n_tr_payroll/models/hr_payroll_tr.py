# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .tr_payroll_engine import compute_tr_monthly_payroll, compute_tr_severance

PAYROLL_USER_GROUP = "hr_payroll.group_hr_payroll_user"


class _TrPayrollNamespace:
    """Attribute bag exposed to the Türkiye salary rule expressions."""

    def __init__(self, **values):
        self.__dict__.update(values)


class HrVersionTr(models.Model):
    _inherit = "hr.version"

    tr_worker_type = (
        fields.Selection(
            selection=[
                ("normal", "Standard Employee (4/a - 01)"),
                ("retired", "Retired Employee (SGDP - 02)"),
            ],
            string="SGK Worker Type",
            default="normal",
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_disability_degree = (
        fields.Selection(
            selection=[
                ("none", "None"),
                ("1", "1st Degree (GVK m.31)"),
                ("2", "2nd Degree (GVK m.31)"),
                ("3", "3rd Degree (GVK m.31)"),
            ],
            string="Disability Tax Relief",
            default="none",
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_apply_5510_incentive = (
        fields.Boolean(
            string="5510 Treasury Incentive",
            default=True,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_bes_enrolled = (
        fields.Boolean(
            string="BES Auto-Enrollment (%3)",
            default=False,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_muhsgk_code = (
        fields.Selection(
            selection=[
                ("011", "011 - Minimum Wage"),
                ("012", "012 - Other Wages"),
            ],
            string="MUHSGK Payment Code",
            default="012",
            groups=PAYROLL_USER_GROUP,
        )
    )


class HrEmployeeTr(models.Model):
    _inherit = "hr.employee"

    tr_worker_type = (
        fields.Selection(
            related="version_id.tr_worker_type",
            readonly=False,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_disability_degree = (
        fields.Selection(
            related="version_id.tr_disability_degree",
            readonly=False,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_apply_5510_incentive = (
        fields.Boolean(
            related="version_id.tr_apply_5510_incentive",
            readonly=False,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_bes_enrolled = (
        fields.Boolean(
            related="version_id.tr_bes_enrolled",
            readonly=False,
            groups=PAYROLL_USER_GROUP,
        )
    )
    tr_muhsgk_code = (
        fields.Selection(
            related="version_id.tr_muhsgk_code",
            readonly=False,
            groups=PAYROLL_USER_GROUP,
        )
    )


class HrPayslipTr(models.Model):
    _inherit = "hr.payslip"

    tr_sgk_days = fields.Integer(string="SGK Prime Days", default=30)
    tr_prior_cum_gv_base = (
        fields.Float(
            string="Prior Cumulative GV Base (TRY)",
            compute="_compute_tr_prior_cum_gv_base",
            store=True,
            readonly=False,
            digits=(16, 2),
        )
    )
    tr_gv_base_month = (
        fields.Float(
            string="Monthly GV Base (TRY)",
            compute="_compute_tr_summary_fields",
            store=True,
            digits=(16, 2),
        )
    )
    tr_cum_gv_base_after = (
        fields.Float(
            string="Cumulative GV Base After (TRY)",
            compute="_compute_tr_summary_fields",
            store=True,
            digits=(16, 2),
        )
    )
    tr_sgk_base = (
        fields.Float(
            string="SGK PEK Base (TRY)",
            compute="_compute_tr_summary_fields",
            store=True,
            digits=(16, 2),
        )
    )

    @api.depends("employee_id", "date_from", "company_id")
    def _compute_tr_prior_cum_gv_base(self):
        for slip in self:
            if not slip.employee_id or not slip.date_from:
                slip.tr_prior_cum_gv_base = 0.0
                continue
            year_start = date(slip.date_from.year, 1, 1)
            search_domain = [
                ("employee_id", "=", slip.employee_id.id),
                ("company_id", "=", slip.company_id.id),
                ("state", "in", ("draft", "validated", "paid")),
                ("date_from", ">=", year_start),
                ("date_from", "<", slip.date_from),
                ("credit_note", "=", False),
                ("compute_date", "!=", False),
            ]
            if slip.id and isinstance(slip.id, int):
                search_domain.append(("id", "!=", slip.id))
            earlier = self.search(search_domain)
            if earlier:
                slip.tr_prior_cum_gv_base = round(
                    sum(earlier.mapped("tr_gv_base_month")), 2
                )
            elif not slip.tr_prior_cum_gv_base:
                slip.tr_prior_cum_gv_base = 0.0

    @api.depends("line_ids.total", "line_ids.code", "tr_prior_cum_gv_base")
    def _compute_tr_summary_fields(self):
        for slip in self:
            totals_by_code = {
                line.code: line.total for line in slip.line_ids
            }
            slip.tr_gv_base_month = round(
                totals_by_code.get("TR_GV_MATRAH", 0.0), 2
            )
            slip.tr_sgk_base = round(
                totals_by_code.get("TR_SGK_MATRAH", 0.0), 2
            )
            slip.tr_cum_gv_base_after = round(
                slip.tr_prior_cum_gv_base + slip.tr_gv_base_month, 2
            )

    def _tr_payroll_breakdown(self) -> dict[str, float]:
        """Calculate Türkiye statutory figures for this payslip."""
        self.ensure_one()
        today = fields.Date.today()
        year = self.date_from.year if self.date_from else today.year
        month_index = self.date_from.month if self.date_from else today.month
        parameter = self.env[
            "complete.tr.payroll.parameter"
        ].get_for_year(year, company_id=self.company_id.id)
        engine_config = parameter.to_engine_config()
        contract = self.version_id
        base_gross = contract.wage if contract else 0.0
        extra_gross = sum(
            input_line.amount
            for input_line in self.input_line_ids
            if input_line.code in ("TR_BONUS", "TR_OVERTIME")
        )
        return compute_tr_monthly_payroll(
            config=engine_config,
            gross_wage=base_gross + extra_gross,
            prior_cum_gv_base=self.tr_prior_cum_gv_base,
            month_index=month_index,
            days_worked=self.tr_sgk_days or 30,
            worker_type=contract.tr_worker_type if contract else "normal",
            disability_degree=(
                contract.tr_disability_degree if contract else "none"
            ),
            apply_5510_incentive=(
                contract.tr_apply_5510_incentive if contract else True
            ),
            bes_enrolled=contract.tr_bes_enrolled if contract else False,
        )

    def compute_sheet(self):
        self._compute_tr_prior_cum_gv_base()
        parent_result = super().compute_sheet()
        return parent_result

    def _get_localdict(
        self,
        work_entries=None,
    ):
        self._compute_tr_prior_cum_gv_base()
        local_context = super()._get_localdict(work_entries=work_entries)
        local_context["payroll"] = _TrPayrollNamespace(
            tr=_TrPayrollNamespace(**self._tr_payroll_breakdown())
        )
        return local_context

    def compute_tr_severance_preview(
        self,
        start_date: date,
        end_date: date,
        gross_monthly_package: float | None = None,
        include_notice_pay: bool = True,
    ) -> dict[str, float | int]:
        """Compute Kıdem & İhbar severance preview for this payslip."""
        self.ensure_one()
        parameter = self.env[
            "complete.tr.payroll.parameter"
        ].get_for_year(end_date.year, company_id=self.company_id.id)
        if gross_monthly_package is not None:
            monthly_package = gross_monthly_package
        elif self.version_id:
            monthly_package = self.version_id.wage
        else:
            monthly_package = 0.0
        return compute_tr_severance(
            config=parameter.to_engine_config(),
            start_date=start_date,
            end_date=end_date,
            gross_monthly_package=monthly_package,
            prior_cum_gv_base=(
                self.tr_cum_gv_base_after or self.tr_prior_cum_gv_base
            ),
            include_notice_pay=include_notice_pay,
        )


class HrPayslipRunTr(models.Model):
    _inherit = "hr.payslip.run"

    tr_declaration_id = (
        fields.Many2one(
            comodel_name="complete.tr.declaration",
            string="MUHSGK Declaration",
            readonly=True,
            copy=False,
        )
    )

    def action_populate_muhsgk_declaration(self):
        """Roll validated or computed payslips into a MUHSGK declaration."""
        self.ensure_one()
        slips = self.slip_ids.filtered(
            lambda slip: not slip.credit_note
            and (
                slip.state in ("validated", "paid")
                or (
                    slip.state == "draft"
                    and any(
                        line.code == "TR_BRUT" for line in slip.line_ids
                    )
                )
            )
        )
        if not slips:
            raise UserError(
                self.env._(
                    "No validated or computed payslips found in batch '%s'.",
                    self.name,
                )
            )
        reference_date = self.date_start or fields.Date.today()
        period_month = str(reference_date.month)
        year = reference_date.year

        totals_by_code = {}
        stamp_tax_total = 0.0
        sgk_total = 0.0
        for slip in slips:
            slip_lines = {line.code: line.total for line in slip.line_ids}
            gross = slip_lines.get("TR_BRUT", 0.0)
            gv_payable = abs(slip_lines.get("TR_GV_ODENECEK", 0.0))
            dv_payable = abs(slip_lines.get("TR_DV_ODENECEK", 0.0))
            sgk_total += slip_lines.get("TR_SGK_MATRAH", 0.0)
            if slip.version_id:
                bucket_code = slip.version_id.tr_muhsgk_code
            else:
                bucket_code = "012"
            bucket = totals_by_code.setdefault(
                bucket_code,
                {"base": 0.0, "tax": 0.0, "count": 0},
            )
            bucket["base"] += gross
            bucket["tax"] += gv_payable
            bucket["count"] += 1
            stamp_tax_total += dv_payable

        declaration_lines = []
        sequence = 10
        code_labels = {
            "011": self.env._("011 - Minimum Wage Payments (Payroll)"),
            "012": self.env._("012 - Other Wage Payments (Payroll)"),
        }
        for bucket_code, bucket in sorted(totals_by_code.items()):
            declaration_lines.append(
                Command.create(
                    {
                        "sequence": sequence,
                        "section": "muhsgk_summary",
                        "code": bucket_code,
                        "description": self.env._(
                            "%(label)s (%(count)s employees)",
                            label=code_labels.get(bucket_code, bucket_code),
                            count=bucket["count"],
                        ),
                        "base_amount": round(bucket["base"], 2),
                        "tax_amount": round(bucket["tax"], 2),
                    }
                )
            )
            sequence += 10

        Declaration = self.env["complete.tr.declaration"]
        notes = self.env._(
            "Populated from Payroll Batch '%(batch)s' (%(count)s payslips, "
            "SGK PEK total: %(pek).2f TRY, Payroll Stamp Tax: %(dv).2f TRY).",
            batch=self.name,
            count=len(slips),
            pek=sgk_total,
            dv=stamp_tax_total,
        )
        existing = self.tr_declaration_id
        if existing and existing.state != "confirmed":
            declaration = existing
            declaration.write(
                {
                    "line_ids": [Command.clear(), *declaration_lines],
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
                    "line_ids": declaration_lines,
                    "has_no_declaration": False,
                    "notes": notes,
                }
            )
            self.tr_declaration_id = declaration.id
        declaration._recompute_totals_from_lines()
        declaration.write(
            {
                "state": "computed",
                "payable_stamp_tax": round(stamp_tax_total, 2),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("MUHSGK Declaration"),
            "res_model": "complete.tr.declaration",
            "res_id": declaration.id,
            "view_mode": "form",
        }
