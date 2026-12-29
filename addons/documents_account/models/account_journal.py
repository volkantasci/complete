# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

from .documents_document import copy_translations

_DOC_MODEL = "documents.document"

_JOURNAL_SUBFOLDER_META = {
    "general": ("Miscellaneous", 10, ["documents_account.ir_actions_server_create_misc_entry"]),
    "purchase": (
        "Purchase",
        20,
        [
            "documents_account.ir_actions_server_create_vendor_bill",
            "documents_account.ir_actions_server_create_vendor_refund",
        ],
    ),
    "bank": ("Bank", 30, ["documents_account.ir_actions_server_bank_statement"]),
    "cash": ("Bank", 30, ["documents_account.ir_actions_server_bank_statement"]),
    "credit": ("Bank", 30, ["documents_account.ir_actions_server_bank_statement"]),
    "sale": (
        "Sales",
        40,
        [
            "documents_account.ir_actions_server_create_customer_invoice",
            "documents_account.ir_actions_server_create_credit_note",
        ],
    ),
}


class HubAccountJournal(models.Model):
    _inherit = "account.journal"

    def _copy_translations(self, source):
        """Copy journal field translations for installed languages plus English."""
        copy_translations(self.env, source, self, ["name"])
        return True

    def copy(self, default=None):
        copies = super().copy(default=default)
        for source, target in zip(self, copies, strict=True):
            target._copy_translations(source)
        return copies

    def _documents_configure_sync(self) -> None:
        """Ensure folder, tag, mapping rule, and pinned server actions exist for each journal."""
        Setting = self.env["documents.account.folder.setting"].sudo()
        Doc = (
            self.env[_DOC_MODEL]
            .sudo()
            .with_context(
                documents_skip_audit=True,
                documents_account_bypass_guard=True,
            )
        )
        Tag = self.env["documents.tag"].sudo()
        finance_fallback = Doc._ensure_account_documents_exist()
        created_settings = Setting
        for journal in self.sudo():
            company = journal.company_id
            root_folder = company.account_folder_id or finance_fallback
            if not root_folder:
                continue
            if not company.account_folder_id:
                company.write({"account_folder_id": root_folder.id})
            folder_label, seq, action_xmlids = _JOURNAL_SUBFOLDER_META.get(
                journal.type, _JOURNAL_SUBFOLDER_META["general"]
            )
            sub = Doc.with_context(active_test=False).search(
                [
                    ("type", "=", "folder"),
                    ("folder_id", "=", root_folder.id),
                    ("name", "=", folder_label),
                    ("company_id", "in", [company.id, False]),
                ],
                limit=1,
            )
            if not sub:
                sub = Doc.create(
                    {
                        "name": folder_label,
                        "type": "folder",
                        "folder_id": root_folder.id,
                        "sequence": seq,
                        "access_internal": "edit",
                        "access_via_link": "none",
                        "company_id": False if not root_folder.company_id else company.id,
                        "owner_id": False,
                    }
                )
            elif not sub.active:
                sub.write({"active": True})
            tag_name = (journal.name or folder_label).strip()
            tag = Tag.search([("name", "=", tag_name)], limit=1)
            if not tag:
                tag = Tag.create({"name": tag_name, "color": 0})
            mapping = Setting.search([("journal_id", "=", journal.id)], limit=1)
            if not mapping:
                mapping = Setting.create(
                    {
                        "company_id": company.id,
                        "journal_id": journal.id,
                        "folder_id": sub.id,
                        "tag_ids": [(6, 0, [tag.id])],
                    }
                )
            created_settings |= mapping
            for axid in action_xmlids:
                act = self.env.ref(axid, raise_if_not_found=False)
                if act:
                    (sub | root_folder)._embed_action(act.id)
        return created_settings

    @api.model_create_multi
    def create(self, vals_list):
        journals = super().create(vals_list)
        journals._documents_configure_sync()
        return journals

    def create_document_from_attachment(self, attachment_ids=None) -> object:
        action = super().create_document_from_attachment(attachment_ids=attachment_ids)
        active_doc_ids = self.env.context.get("documents_active_ids") or []
        if len(active_doc_ids) > 1 and isinstance(action, dict):
            action.pop("res_id", None)
            action["view_mode"] = "list,kanban,form"
            action["views"] = [(False, "list"), (False, "kanban"), (False, "form")]
        return action
