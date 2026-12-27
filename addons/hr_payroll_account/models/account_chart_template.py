# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models


class AccountChartTemplatePayroll(models.AbstractModel):
    _inherit = "account.chart.template"

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        company = company or self.env.company
        self._configure_payroll_account_structures(company)
        return result

    def _get_payroll_account_structures(self, company):
        """Return every pay structure that belongs to the company's country.

        Archived structures are included so a localisation archiving its
        structures until they are needed still receives a salary journal and
        rule accounts when the chart is installed or changed.
        """
        if company.country_id:
            domain = [
                "|",
                ("country_id", "=", company.country_id.id),
                ("country_id", "=", False),
            ]
        else:
            domain = [("country_id", "=", False)]
        return (
            self.env["hr.payroll.structure"]
            .with_context(active_test=False)
            .sudo()
            .search(domain)
        )

    def _get_payroll_salary_journal(self, company):
        """Return the company's salary journal, creating the SLR journal if missing."""
        journal_model = self.env["account.journal"].with_company(company).sudo()
        journal = journal_model.with_context(active_test=False).search(
            [("company_id", "=", company.id), ("code", "=", "SLR")],
            limit=1,
        )
        if journal:
            return journal
        values = {
            "name": _("Salaries"),
            "code": "SLR",
            "type": "general",
            "company_id": company.id,
            "show_on_dashboard": False,
        }
        default_account = company.expense_account_id or company.payable_account_id
        if default_account:
            values["default_account_id"] = default_account.id
        return journal_model.create(values)

    def _get_payroll_rule_accounts(self, rule, company):
        """Return the default debit and credit accounts of a salary rule."""
        empty = self.env["account.account"]
        codes = set(rule.category_ids.mapped("code"))
        rule_code = (rule.code or "").upper()
        is_net = (
            any("NET" in code.upper() for code in codes if code)
            or "NET" in rule_code
        )
        is_deduction = any(
            keyword in code.upper()
            for code in codes
            if code
            for keyword in ("DED", "COMP")
        )
        if is_net:
            return empty, company.payable_account_id
        if is_deduction:
            return empty, company.payable_account_id or company.expense_account_id
        return company.expense_account_id or company.payable_account_id, empty

    def _configure_payroll_account_structure(self, structure, company, journal):
        structure_company = structure.with_company(company)
        if not structure_company.journal_id:
            structure_company.journal_id = journal
        for rule in structure.rule_ids:
            rule_company = rule.with_company(company)
            if rule_company.account_debit or rule_company.account_credit:
                continue
            debit, credit = self._get_payroll_rule_accounts(rule, company)
            values = {}
            if debit:
                values["account_debit"] = debit.id
            if credit:
                values["account_credit"] = credit.id
            if not values:
                continue
            rule_company.write(values)

    def _configure_payroll_account_structures(self, company):
        structures = self._get_payroll_account_structures(company)
        if not structures:
            return
        journal = self._get_payroll_salary_journal(company)
        for structure in structures:
            self._configure_payroll_account_structure(structure, company, journal)
