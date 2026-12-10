# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, wizard


def _post_init_hook(env) -> None:
    """Pin the Sign action across standard root folders plus Legal and Finance subfolders."""
    doc_env = env["documents.document"].sudo()
    sign_action = env.ref(
        "documents_sign.ir_actions_server_create_sign_template_direct",
        raise_if_not_found=False,
    )
    if not sign_action:
        return
    seed_targets = (
        ("documents", "document_admin_folder"),
        ("documents", "document_internal_folder"),
        ("documents", "document_inbox_folder"),
        ("documents_sign", "document_sign_folder"),
    )
    doc_env._data_embed_if_records_exist(
        [f"{mod}.{xml_name}" for mod, xml_name in seed_targets],
        ["documents_sign.ir_actions_server_create_sign_template_direct"],
    )
    for tree_xmlid in ("documents.document_legal_folder", "documents.document_finance_folder"):
        root = env.ref(tree_xmlid, raise_if_not_found=False)
        if root and root.type == "folder":
            branch_folders = doc_env.with_context(active_test=False).search(
                [("id", "child_of", root.id), ("type", "=", "folder")]
            )
            branch_folders._embed_action(sign_action.id)
