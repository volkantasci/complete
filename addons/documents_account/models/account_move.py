# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, models
from odoo import fields as of

from .documents_document import extract_embedded_pdf_bytes

_DOC_MODEL = "documents.document"


def _is_bank_statement_syncable(attachment) -> bool:
    mime = (attachment.mimetype or "").lower()
    fname = (attachment.name or "").lower()
    return (
        "pdf" in mime
        or mime.startswith("image/")
        or fname.endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp"))
    )


def _is_xml_attachment(attachment) -> bool:
    mime = (attachment.mimetype or "").lower()
    fname = (attachment.name or "").lower()
    return "xml" in mime or fname.endswith(".xml")


class HubAccountMove(models.Model):
    _inherit = "account.move"

    suspense_statement_line_id = of.Many2one(
        comodel_name="account.bank.statement.line",
        string="Suspense Statement Line",
        index="btree_not_null",
        copy=False,
    )
    has_documents = of.Boolean(
        string="Has Linked Documents",
        compute="_compute_has_documents",
    )

    def _compute_has_documents(self) -> None:
        if not self.ids:
            self.has_documents = False
            return
        grouped = self.env[_DOC_MODEL]._read_group(
            domain=[
                ("res_model", "=", "account.move"),
                ("res_id", "in", self.ids),
                ("type", "!=", "folder"),
            ],
            groupby=["res_id"],
            aggregates=["__count"],
        )
        present_ids = {res_id for res_id, count in grouped if count}
        for move in self:
            move.has_documents = move.id in present_ids

    def _get_document_for_attachments(self, attachment_ids) -> object:
        self.ensure_one()
        ids = attachment_ids.ids if hasattr(attachment_ids, "ids") else list(attachment_ids or [])
        if not ids:
            return self.env[_DOC_MODEL]
        return (
            self.env[_DOC_MODEL]
            .sudo()
            .search(
                [
                    ("attachment_id", "in", ids),
                    ("type", "!=", "folder"),
                ]
            )
        )

    def _sync_partner_on_document(self) -> None:
        Doc = self.env[_DOC_MODEL].sudo().with_context(documents_account_bypass_guard=True)
        for move in self:
            linked = Doc.search(
                [
                    ("res_model", "=", "account.move"),
                    ("res_id", "=", move.id),
                    ("type", "!=", "folder"),
                ]
            )
            if linked:
                linked.write({"partner_id": move.partner_id.id or False})

    def write(self, vals):
        tracked_keys = {"message_main_attachment_id", "journal_id", "partner_id"}
        should_sync = bool(tracked_keys & set(vals)) and not self.env.context.get("no_document")
        prev_journals = {}
        prev_main_atts = {}
        if should_sync:
            for move in self:
                prev_journals[move.id] = move.journal_id
                prev_main_atts[move.id] = move.message_main_attachment_id
        outcome = super().write(vals)
        if not should_sync:
            return outcome
        Doc = self.env[_DOC_MODEL].sudo().with_context(documents_account_bypass_guard=True)
        for move in self:
            if "message_main_attachment_id" in vals and move.message_main_attachment_id:
                old_att = prev_main_atts.get(move.id)
                new_att = move.message_main_attachment_id
                if old_att and old_att != new_att:
                    existing_doc = Doc.search(
                        [
                            ("res_model", "=", "account.move"),
                            ("res_id", "=", move.id),
                            ("attachment_id", "=", old_att.id),
                        ],
                        limit=1,
                    )
                    if existing_doc:
                        existing_doc.write(
                            {
                                "attachment_id": new_att.id,
                                "name": new_att.name or existing_doc.name,
                            }
                        )
                    else:
                        new_att._account_update_or_create_documents(move)
                else:
                    new_att._account_update_or_create_documents(move)
            if "journal_id" in vals:
                old_journal = prev_journals.get(move.id)
                if old_journal and old_journal != move.journal_id:
                    linked_docs = Doc.search(
                        [
                            ("res_model", "=", "account.move"),
                            ("res_id", "=", move.id),
                            ("type", "!=", "folder"),
                        ]
                    )
                    linked_atts = linked_docs.mapped("attachment_id")
                    if linked_atts:
                        linked_atts._account_update_or_create_documents(
                            move, old_journal=old_journal
                        )
                    else:
                        self.env["ir.attachment"]._apply_journal_mapping_to_docs(
                            linked_docs, move, old_journal=old_journal
                        )
            if "partner_id" in vals:
                move._sync_partner_on_document()
        return outcome

    def button_reconcile_with_st_line(self) -> dict:
        self.ensure_one()
        st_line = self.suspense_statement_line_id
        if not st_line:
            return {"type": "ir.actions.act_window_close"}
        helper = getattr(st_line, "_action_open_bank_reconciliation_widget", None)
        if callable(helper):
            return helper(
                extra_domain=[("id", "=", st_line.id)],
                default_context={"search_default_journal_id": st_line.journal_id.id},
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Bank Reconciliation"),
            "res_model": "account.bank.statement.line",
            "res_id": st_line.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def action_view_documents_account_move(self) -> dict:
        self.ensure_one()
        mapping = (
            self.env["documents.account.folder.setting"]
            .sudo()
            .search([("journal_id", "=", self.journal_id.id)], limit=1)
        )
        folder = mapping.folder_id if mapping else self.company_id.account_folder_id
        ctx = {
            "default_res_model": "account.move",
            "default_res_id": self.id,
            "default_partner_id": self.partner_id.id or False,
            "documents_linked_records_domain": [
                ("res_model", "=", "account.move"),
                ("res_id", "=", self.id),
                ("type", "!=", "folder"),
            ],
        }
        if folder:
            ctx["searchpanel_default_user_folder_id"] = folder.id
            ctx["default_folder_id"] = folder.id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Documents"),
            "res_model": _DOC_MODEL,
            "view_mode": "kanban,list,activity",
            "views": [(False, "kanban"), (False, "list"), (False, "activity")],
            "domain": [
                ("res_model", "=", "account.move"),
                ("res_id", "=", self.id),
                ("type", "!=", "folder"),
            ],
            "context": ctx,
        }


class HubAccountDocumentImportMixin(models.AbstractModel):
    _inherit = "account.document.import.mixin"

    def _fix_attachments_on_record_from_files_data(self, valid_files_data, extra_files_data):
        result = super()._fix_attachments_on_record_from_files_data(
            valid_files_data, extra_files_data
        )
        valid_atts = self._from_files_data(valid_files_data)
        if valid_atts:
            valid_atts._account_update_or_create_documents(self)
        return result


class HubAccountAttachment(models.Model):
    _inherit = "ir.attachment"

    def _get_pdf_raw(self):
        raw_pdf = super()._get_pdf_raw()
        if raw_pdf:
            return raw_pdf
        if len(self) == 1 and _is_xml_attachment(self):
            att_sudo = self.sudo()
            embedded = extract_embedded_pdf_bytes(
                self.env,
                raw_payload=att_sudo.raw,
                fname=att_sudo.name or "",
                mimetype=att_sudo.mimetype or "",
            )
            if embedded:
                return embedded
        return raw_pdf

    @api.model
    def _apply_journal_mapping_to_docs(self, docs, record, old_journal=None) -> None:
        if not docs or not record:
            return
        Setting = self.env["documents.account.folder.setting"].sudo()
        journal = record.journal_id if "journal_id" in record._fields else False
        if not journal:
            return
        new_map = Setting.search([("journal_id", "=", journal.id)], limit=1)
        old_tags = self.env["documents.tag"].sudo()
        if old_journal and old_journal != journal:
            old_map = Setting.search([("journal_id", "=", old_journal.id)], limit=1)
            old_tags = old_map.tag_ids
        write_vals = {
            "res_model": record._name,
            "res_id": record.id,
        }
        if "company_id" in record._fields and record.company_id:
            write_vals["company_id"] = record.company_id.id
        if "partner_id" in record._fields:
            write_vals["partner_id"] = record.partner_id.id or False
        if new_map:
            write_vals["folder_id"] = new_map.folder_id.id
            tag_cmds = [Command.unlink(tid) for tid in (old_tags - new_map.tag_ids).ids]
            tag_cmds += [Command.link(tid) for tid in new_map.tag_ids.ids]
            if tag_cmds:
                write_vals["tag_ids"] = tag_cmds
        docs.sudo().with_context(documents_account_bypass_guard=True, no_document=True).write(
            write_vals
        )

    def _account_update_or_create_documents(self, record, old_journal=None) -> object:
        """Link, move, and tag Documents matching self for an account.move or bank statement."""
        Doc = (
            self.env[_DOC_MODEL]
            .sudo()
            .with_context(documents_account_bypass_guard=True, no_document=True)
        )
        if not record or not self:
            return Doc
        journal = record.journal_id if "journal_id" in record._fields else False
        if not journal:
            return Doc
        mapping = (
            self.env["documents.account.folder.setting"]
            .sudo()
            .search([("journal_id", "=", journal.id)], limit=1)
        )
        if not mapping:
            return Doc
        synced = Doc
        for att in self.sudo():
            if att.res_field:
                continue
            existing = Doc.with_context(active_test=False).search(
                [("attachment_id", "=", att.id), ("type", "!=", "folder")],
                limit=1,
            )
            if existing:
                self._apply_journal_mapping_to_docs(existing, record, old_journal=old_journal)
                synced |= existing
            else:
                vals = {
                    "name": att.name or record.display_name,
                    "type": "binary",
                    "attachment_id": att.id,
                    "folder_id": mapping.folder_id.id,
                    "res_model": record._name,
                    "res_id": record.id,
                    "company_id": (
                        record.company_id.id
                        if "company_id" in record._fields and record.company_id
                        else mapping.company_id.id
                    ),
                    "partner_id": (
                        record.partner_id.id if "partner_id" in record._fields else False
                    ),
                    "tag_ids": [Command.set(mapping.tag_ids.ids)],
                }
                synced |= Doc.create(vals)
        return synced

    def _sync_accounting_attachments(self) -> None:
        if self.env.context.get("no_document"):
            return
        for att in self.sudo():
            if att.res_field or not att.res_id:
                continue
            if att.res_model == "account.move":
                move = self.env["account.move"].sudo().browse(att.res_id).exists()
                if move and (move.move_type == "entry" or _is_xml_attachment(att)):
                    att._account_update_or_create_documents(move)
            elif att.res_model == "account.bank.statement" and _is_bank_statement_syncable(att):
                stmt = self.env["account.bank.statement"].sudo().browse(att.res_id).exists()
                if stmt:
                    att._account_update_or_create_documents(stmt)

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        created._sync_accounting_attachments()
        return created

    def write(self, vals):
        changed_link = "res_model" in vals or "res_id" in vals
        outcome = super().write(vals)
        if changed_link:
            self._sync_accounting_attachments()
        return outcome
