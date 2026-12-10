# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import controllers, models


def _documents_account_post_init(env) -> None:
    """Provision Finance subfolders and synchronize every existing company journal."""
    doc_env = env["documents.document"].sudo()
    finance = doc_env._ensure_account_documents_exist()
    if finance:
        companies = env["res.company"].sudo().search([("account_folder_id", "=", False)])
        if companies:
            companies.write({"account_folder_id": finance.id})
    env["account.journal"].sudo().search([])._documents_configure_sync()
    doc_env._data_embed_if_records_exist(
        ["documents.document_inbox_folder"],
        [
            "documents_account.ir_actions_server_create_vendor_bill",
            "documents_account.ir_actions_server_create_vendor_refund",
        ],
    )
