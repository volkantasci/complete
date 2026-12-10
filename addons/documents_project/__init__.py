# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _documents_project_post_init(env) -> None:
    """Assign default Projects root folder, seed status tags, and create folders for projects."""
    root = env.ref("documents_project.document_project_folder", raise_if_not_found=False)
    if root:
        companies = env["res.company"].sudo().search([("documents_project_folder_id", "=", False)])
        if companies:
            companies.write({"documents_project_folder_id": root.id})
    env["documents.tag"].sudo()._ensure_documents_project_tags_exist()
    unassigned = (
        env["project.project"]
        .sudo()
        .with_context(active_test=False)
        .search([("documents_folder_id", "=", False)])
    )
    if unassigned:
        unassigned._create_missing_folders()
