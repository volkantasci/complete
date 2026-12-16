# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, wizards  # doc-pay


def _documents_hr_payroll_post_init(env) -> None:  # doc-pay
    """Provision employee Payroll subfolders and grant the payroll documents group."""
    companies = env["res.company"].sudo().search([])  # doc-pay
    companies._ensure_payroll_documents_groups()  # doc-pay
    employees = (
        env["hr.employee"]
        .sudo()
        .with_context(active_test=False)  # doc-pay
        .search([])
    )
    folderless = employees.filtered(  # doc-pay
        lambda emp: not emp.hr_employee_folder_id  # doc-pay
    )
    if folderless:
        folderless._generate_employee_documents_folders()  # doc-pay
    employees._ensure_payroll_subfolders()  # doc-pay
    for company in companies:
        company._grant_payroll_folder_edit_rights(  # doc-pay
            employees.filtered(
                lambda emp, company=company: emp.company_id == company  # doc-pay
            )
        )
