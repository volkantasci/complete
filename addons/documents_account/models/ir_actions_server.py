# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_ACCOUNT_CREATE_CHOICES = [
    ("account.move.in_invoice", "Vendor Bill"),
    ("account.move.out_invoice", "Customer Invoice"),
    ("account.move.in_refund", "Vendor Refund"),
    ("account.move.out_refund", "Credit Note"),
    ("account.move.entry", "Miscellaneous Operations"),
    ("account.bank.statement", "Bank Statement"),
    ("account.move.in_receipt", "Purchase Receipt"),
]

_CREATE_KEY_TO_JOURNAL_TYPES = {
    "account.move.in_invoice": ("purchase",),
    "account.move.in_refund": ("purchase",),
    "account.move.in_receipt": ("purchase",),
    "account.move.out_invoice": ("sale",),
    "account.move.out_refund": ("sale",),
    "account.move.entry": ("general",),
    "account.bank.statement": ("bank", "cash", "credit"),
}

_ALLOWED_CHILD_FIELD_NAMES = frozenset({"folder_id", "tag_ids"})


def _parse_id_list(raw_val) -> list[int]:
    if not raw_val:
        return []
    if isinstance(raw_val, (int, float)):
        return [int(raw_val)]
    try:
        parsed = ast.literal_eval(str(raw_val))
    except (SyntaxError, ValueError):
        return [int(tok) for tok in str(raw_val).split(",") if tok.strip().isdigit()]
    if isinstance(parsed, int):
        return [parsed]
    if isinstance(parsed, (list, tuple, set)):
        return [int(x) for x in parsed if str(x).isdigit()]
    return []


class HubAccountServerAction(models.Model):
    _inherit = "ir.actions.server"

    state = fields.Selection(
        selection_add=[("documents_account_record_create", "New Journal Entry")],
        ondelete={"documents_account_record_create": "cascade"},
    )
    documents_account_create_model = fields.Selection(
        selection=_ACCOUNT_CREATE_CHOICES,
        string="Create Record",
        default="account.move.in_invoice",
    )
    documents_account_move_type = fields.Char(
        string="Derived Move Type",
        compute="_compute_documents_account_move_type",
    )
    documents_account_suitable_journal_ids = fields.Many2many(
        comodel_name="account.journal",
        string="Eligible Journals",
        compute="_compute_documents_account_suitable_journal_ids",
    )
    documents_account_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Journal",
        compute="_compute_documents_account_journal_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', documents_account_suitable_journal_ids)]",
        ondelete="set null",
    )
    documents_folder_id = fields.Many2one(
        comodel_name="documents.document",
        string="Move to Folder",
        domain="[('type', '=', 'folder'), ('shortcut_document_id', '=', False)]",
        compute="_compute_documents_child_helpers",
        inverse="_inverse_documents_folder_id",
    )
    documents_add_tag_ids = fields.Many2many(
        comodel_name="documents.tag",
        relation="documents_srv_act_add_tag_rel",
        column1="action_id",
        column2="tag_id",
        string="Add Tags",
        compute="_compute_documents_child_helpers",
        inverse="_inverse_documents_tag_updates",
    )
    documents_remove_tag_ids = fields.Many2many(
        comodel_name="documents.tag",
        relation="documents_srv_act_remove_tag_rel",
        column1="action_id",
        column2="tag_id",
        string="Remove Tags",
        compute="_compute_documents_child_helpers",
        inverse="_inverse_documents_tag_updates",
    )

    @api.depends("documents_account_create_model")
    def _compute_documents_account_move_type(self) -> None:
        for act in self:
            key = act.documents_account_create_model or ""
            act.documents_account_move_type = (
                key.removeprefix("account.move.") if key.startswith("account.move.") else False
            )

    @api.depends("documents_account_create_model")
    def _compute_documents_account_suitable_journal_ids(self) -> None:
        Journal = self.env["account.journal"]
        for act in self:
            jtypes = _CREATE_KEY_TO_JOURNAL_TYPES.get(act.documents_account_create_model or (), ())
            act.documents_account_suitable_journal_ids = (
                Journal.search(
                    [("company_id", "=", self.env.company.id), ("type", "in", list(jtypes))]
                )
                if jtypes
                else Journal
            )

    @api.depends("documents_account_create_model")
    def _compute_documents_account_journal_id(self) -> None:
        for act in self:
            jtypes = _CREATE_KEY_TO_JOURNAL_TYPES.get(act.documents_account_create_model or (), ())
            if (
                act.documents_account_journal_id
                and act.documents_account_journal_id.type not in jtypes
            ):
                act.documents_account_journal_id = False

    @api.depends(
        "child_ids",
        "child_ids.update_field_id",
        "child_ids.value",
        "child_ids.resource_ref",
        "child_ids.update_m2m_operation",
    )
    def _compute_documents_child_helpers(self) -> None:
        Doc = self.env["documents.document"]
        Tag = self.env["documents.tag"]
        for act in self:
            target_folder = Doc
            add_ids: list[int] = []
            remove_ids: list[int] = []
            for child in act.child_ids.filtered(lambda c: c.state == "object_write"):
                fname = child.update_field_id.name
                if fname == "folder_id":
                    if child.resource_ref and child.resource_ref._name == "documents.document":
                        target_folder = child.resource_ref
                    else:
                        parsed = _parse_id_list(child.value)
                        target_folder = Doc.browse(parsed[:1]).exists() if parsed else Doc
                elif fname == "tag_ids":
                    ids = _parse_id_list(child.value)
                    if child.update_m2m_operation == "remove":
                        remove_ids.extend(ids)
                    else:
                        add_ids.extend(ids)
            act.documents_folder_id = target_folder
            act.documents_add_tag_ids = Tag.browse(add_ids).exists()
            act.documents_remove_tag_ids = Tag.browse(remove_ids).exists()

    def _get_doc_field_record(self, field_name: str):
        return (
            self.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", "documents.document"), ("name", "=", field_name)], limit=1)
        )

    def _inverse_documents_folder_id(self) -> None:
        folder_field = self._get_doc_field_record("folder_id")
        doc_model = self.env.ref("documents.model_documents_document")
        for act in self:
            existing = act.child_ids.filtered(
                lambda c: c.state == "object_write" and c.update_field_id.name == "folder_id"
            )
            if act.documents_folder_id:
                vals = {
                    "name": f"Move to {act.documents_folder_id.name}",
                    "model_id": doc_model.id,
                    "state": "object_write",
                    "update_path": "folder_id",
                    "update_field_id": folder_field.id,
                    "evaluation_type": "value",
                    "value": str(act.documents_folder_id.id),
                }
                if existing:
                    existing[:1].write(vals)
                    if len(existing) > 1:
                        existing[1:].unlink()
                else:
                    vals["parent_id"] = act.id
                    self.create(vals)
            elif existing:
                existing.unlink()

    def _inverse_documents_tag_updates(self) -> None:
        tag_field = self._get_doc_field_record("tag_ids")
        doc_model = self.env.ref("documents.model_documents_document")
        for act in self:
            overlap = act.documents_add_tag_ids & act.documents_remove_tag_ids
            if overlap:
                raise ValidationError(
                    self.env._(
                        "Cannot both add and remove the same tag(s): %s.",
                        ", ".join(overlap.mapped("name")),
                    )
                )
            for op, tag_set, label in (
                ("add", act.documents_add_tag_ids, "Add Tags"),
                ("remove", act.documents_remove_tag_ids, "Remove Tags"),
            ):
                existing = act.child_ids.filtered(
                    lambda c, target_op=op: (
                        c.state == "object_write"
                        and c.update_field_id.name == "tag_ids"
                        and (c.update_m2m_operation or "add") == target_op
                    )
                )
                if tag_set:
                    vals = {
                        "name": label,
                        "model_id": doc_model.id,
                        "state": "object_write",
                        "update_path": "tag_ids",
                        "update_field_id": tag_field.id,
                        "update_m2m_operation": op,
                        "evaluation_type": "value",
                        "value": str(tag_set.ids),
                    }
                    if existing:
                        existing[:1].write(vals)
                        if len(existing) > 1:
                            existing[1:].unlink()
                    else:
                        vals["parent_id"] = act.id
                        self.create(vals)
                elif existing:
                    existing.unlink()

    @api.constrains("state", "model_id", "child_ids")
    def _check_documents_account_action_config(self) -> None:
        for act in self.filtered(lambda a: a.state == "documents_account_record_create"):
            if act.model_id.model != "documents.document":
                raise ValidationError(
                    self.env._("The 'New Journal Entry' server action can only target Documents.")
                )
            folder_moves = 0
            added_tags: set[int] = set()
            removed_tags: set[int] = set()
            for child in act.child_ids:
                fname = child.update_field_id.name or child.update_path or ""
                if child.state != "object_write" or fname not in _ALLOWED_CHILD_FIELD_NAMES:
                    raise ValidationError(
                        self.env._(
                            "Follow-up steps on 'New Journal Entry' actions may only move the "
                            "document folder or update its tags."
                        )
                    )
                if fname == "folder_id":
                    folder_moves += 1
                    if folder_moves > 1:
                        raise ValidationError(
                            self.env._("Only one destination folder update may be configured.")
                        )
                elif fname == "tag_ids":
                    ids = set(_parse_id_list(child.value))
                    if child.update_m2m_operation == "remove":
                        removed_tags |= ids
                    else:
                        added_tags |= ids
            if added_tags & removed_tags:
                raise ValidationError(
                    self.env._("The same tag cannot appear in both Add Tags and Remove Tags.")
                )

    def _run_action_documents_account_record_create_multi(self, eval_context=None):
        self.ensure_one()
        records = (eval_context or {}).get("records")
        if not records:
            active_ids = self.env.context.get("active_ids") or (
                [self.env.context["active_id"]] if self.env.context.get("active_id") else []
            )
            records = self.env["documents.document"].browse(active_ids).exists()
        if not records:
            return False
        journal = self.documents_account_journal_id or None
        if self.documents_account_create_model == "account.bank.statement":
            action_res = records.account_create_account_bank_statement(journal_id=journal)
        else:
            move_type = self.documents_account_move_type or "in_invoice"
            action_res = records.account_create_account_move(
                move_type=move_type, journal_id=journal
            )
        if self.documents_folder_id:
            records.sudo().with_context(documents_account_bypass_guard=True).write(
                {"folder_id": self.documents_folder_id.id}
            )
        tag_cmds = [(4, t.id) for t in self.documents_add_tag_ids] + [
            (3, t.id) for t in self.documents_remove_tag_ids
        ]
        if tag_cmds:
            records.sudo().with_context(documents_account_bypass_guard=True).write(
                {"tag_ids": tag_cmds}
            )
        return action_res
