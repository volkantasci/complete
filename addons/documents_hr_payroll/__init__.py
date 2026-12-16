# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, wizards


def _documents_hr_payroll_post_init(env) -> None:
    """Provision employee Payroll subfolders and grant the payroll documents group."""
    companies = env["res.company"].sudo().search([])
    companies._ensure_payroll_documents_groups()
    employees = (
        env["hr.employee"]
        .sudo()
        .with_context(active_test=False)
        .search([])
    )
    folderless = employees.filtered(
        lambda emp: not emp.hr_employee_folder_id
    )
    if folderless:
        folderless._generate_employee_documents_folders()
    employees._ensure_payroll_subfolders()
    for company in companies:
        company._grant_payroll_folder_edit_rights(
            employees.filtered(
                lambda emp, company=company: emp.company_id == company
            )
        )
