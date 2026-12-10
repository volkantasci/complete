# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _documents_approval_post_init(env) -> None:
    """Assign the seeded Approvals workspace folder to companies missing one."""
    folder = env.ref("documents_approvals.document_approvals_folder", raise_if_not_found=False)
    if not folder:
        return
    companies = env["res.company"].sudo().search([("approvals_folder_id", "=", False)])
    if companies:
        companies.write({"approvals_folder_id": folder.id})
