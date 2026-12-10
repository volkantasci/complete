# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _documents_hr_post_init(env) -> None:
    """Provision HR functional groups, company Employees root folders, and employee folders."""
    companies = env["res.company"].sudo().search([])
    companies._generate_missing_documents_hr_groups()
    companies._generate_employee_documents_main_folders()
    contracts_tag = env.ref("documents_hr.documents_hr_tag_contracts", raise_if_not_found=False)
    if contracts_tag:
        for company in companies.filtered(lambda c: not c.documents_hr_contracts_tags):
            company.write({"documents_hr_contracts_tags": [(4, contracts_tag.id)]})
    employees = (
        env["hr.employee"]
        .sudo()
        .with_context(active_test=False)
        .search([("hr_employee_folder_id", "=", False)])
    )
    employees._generate_employee_documents_folders()
