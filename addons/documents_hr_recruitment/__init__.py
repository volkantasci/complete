# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _documents_hr_recruitment_post_init(env) -> None:
    """Assign the seeded Recruitment folder to companies missing one and pin Create an Applicant."""
    folder = env.ref(
        "documents_hr_recruitment.document_recruitment_folder", raise_if_not_found=False
    )
    if not folder:
        return
    companies = env["res.company"].sudo().search([("recruitment_folder_id", "=", False)])
    if companies:
        companies.write({"recruitment_folder_id": folder.id})
    env["documents.document"].sudo()._data_embed_if_records_exist(
        ["documents_hr_recruitment.document_recruitment_folder"],
        ["documents_hr_recruitment.ir_actions_server_create_hr_applicant"],
    )
