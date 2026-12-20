# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import Counter

from markupsafe import Markup, escape
from odoo import models


class EsgReportHr(models.Model):
    _inherit = "esg.report"

    def _esg_hr_employees(self):
        self.ensure_one()
        self.env.flush_all()
        company = self.company_id or self.env.company
        return self.env["esg.employee.report"].sudo().search(
            [("company_id", "=", company.id)]
        )

    def _esg_hr_median(self, values):
        ordered = sorted(value for value in values if value)
        if not ordered:
            return 0.0
        middle = len(ordered) // 2
        if len(ordered) % 2:
            return ordered[middle]
        return (ordered[middle - 1] + ordered[middle]) / 2.0

    def _esg_hr_pay_gap(self, employees):
        male_wages = [employee.wage for employee in employees if employee.sex == "male"]
        female_wages = [employee.wage for employee in employees if employee.sex == "female"]
        if not male_wages or not female_wages:
            return False
        male_median = self._esg_hr_median(male_wages)
        female_median = self._esg_hr_median(female_wages)
        if not all((male_median, female_median)):
            return False
        return round((male_median - female_median) / male_median * 100.0, 2)

    def _esg_hr_table(self, headers, rows):
        chunks = ["<table class='o_esg_hr_table'><thead><tr>"]
        for header in headers:
            chunks.append(f"<th>{escape(header)}</th>")
        chunks.append("</tr></thead><tbody>")
        if rows:
            for row in rows:
                chunks.append("<tr>")
                for cell in row:
                    chunks.append(f"<td>{escape(str(cell))}</td>")
                chunks.append("</tr>")
        else:
            chunks.append(
                f"<tr><td colspan='{len(headers)}'>"
                f"{escape(self.env._('No employee data available.'))}</td></tr>"
            )
        chunks.append("</tbody></table>")
        return Markup("".join(chunks))

    def _esg_hr_grouped_rows(self, employees, value_getter):
        counts = Counter()
        for employee in employees:
            counts[value_getter(employee)] += 1
        total = len(employees) or 1
        rows = []
        for label, count in sorted(counts.items(), key=lambda item: (-item[1], str(item[0]))):
            rows.append((label, count, f"{count / total * 100.0:.2f}%"))
        return rows

    def _get_knowledge_report_hr_data(self, as_html=False):
        self.ensure_one()
        employees = self._esg_hr_employees()
        headcount = len(employees)
        pay_gap = self._esg_hr_pay_gap(employees)
        pay_gap_text = (
            f"{pay_gap:.2f}%" if isinstance(pay_gap, (int, float)) else self.env._("n/a")
        )
        scalar = {
            "headcount": str(headcount),
            "workforce_total": str(headcount),
            "pay_gap": pay_gap_text,
            "gender_pay_gap": pay_gap_text,
        }
        if not as_html:
            return scalar

        unspecified = self.env._("Unspecified")
        sex_labels = {"female": self.env._("Female"), "male": self.env._("Male")}
        workforce_table = self._esg_hr_table(
            ["Sex", "Headcount", "Share"],
            self._esg_hr_grouped_rows(
                employees, lambda employee: sex_labels.get(employee.sex, unspecified)
            ),
        )
        contract_type_table = self._esg_hr_table(
            ["Employee Type", "Headcount", "Share"],
            self._esg_hr_grouped_rows(
                employees,
                lambda employee: employee.employee_type_id.name or unspecified,
            ),
        )
        country_table = self._esg_hr_table(
            ["Country", "Headcount", "Share"],
            self._esg_hr_grouped_rows(
                employees, lambda employee: employee.country_id.name or unspecified
            ),
        )
        department_table = self._esg_hr_table(
            ["Department", "Headcount", "Share"],
            self._esg_hr_grouped_rows(
                employees, lambda employee: employee.department_id.name or unspecified
            ),
        )

        levels = sorted({employee.leadership_level or 0 for employee in employees})
        management_rows = []
        for level in levels:
            level_employees = employees.filtered(
                lambda employee, level=level: (employee.leadership_level or 0) == level
            )
            management_rows.append(
                (
                    level,
                    len(level_employees.filtered(lambda employee: employee.sex == "male")),
                    len(level_employees.filtered(lambda employee: employee.sex == "female")),
                    len(level_employees) - len(
                        level_employees.filtered(
                            lambda employee: employee.sex in ("male", "female")
                        )
                    ),
                    len(level_employees),
                )
            )
        management_gender_table = self._esg_hr_table(
            ["Leadership Level", "Male", "Female", "Unspecified", "Total"],
            management_rows,
        )

        pay_gap_rows = []
        for key, label in (
            ("female", self.env._("Female")),
            ("male", self.env._("Male")),
            (False, unspecified),
        ):
            group = employees.filtered(
                lambda employee, key=key: (employee.sex or False) == key
            )
            wages = [employee.wage for employee in group if employee.wage]
            average = sum(wages) / len(wages) if wages else 0.0
            median = self._esg_hr_median(wages)
            pay_gap_rows.append(
                (
                    label,
                    len(group),
                    f"{average:,.2f}" if wages else "-",
                    f"{median:,.2f}" if wages else "-",
                )
            )
        pay_gap_table = self._esg_hr_table(
            ["Sex", "Headcount", "Average Hourly Wage", "Median Hourly Wage"],
            pay_gap_rows,
        )

        return {
            **scalar,
            "workforce_table": workforce_table,
            "pay_gap_table": pay_gap_table,
            "management_gender_table": management_gender_table,
            "contract_type_table": contract_type_table,
            "country_table": country_table,
            "department_table": department_table,
            "hr_workforce_table": workforce_table,
            "hr_pay_gap_table": pay_gap_table,
            "hr_management_gender_table": management_gender_table,
        }
