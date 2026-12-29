# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import binascii
import xml.etree.ElementTree as ET
from datetime import date

from odoo import api, models
from odoo import fields as of
from odoo.exceptions import AccessError, UserError

_DOC_MODEL = "documents.document"

_XML_PDF_TAGS = frozenset({"EmbeddedDocumentBinaryObject", "Attachment", "BinaryObject"})


def _installed_translation_langs(env) -> set[str]:
    """Installed database languages plus the default English."""
    installed = {code for code, _name in env["res.lang"].sudo().get_installed()}
    installed.add("en_US")
    return installed


def copy_translations(env, source, target, field_names):
    """Copy translations of the given fields from source to target for installed languages."""
    if not source or not target:
        return
    langs = _installed_translation_langs(env)
    for fname in field_names:
        if fname not in source._fields or fname not in target._fields:
            continue
        field = source._fields[fname]
        if not field.translate:
            continue
        translations = source.sudo()._get_stored_translations(fname)
        if not translations:
            continue
        kept = {lang: value for lang, value in translations.items() if lang in langs}
        if not kept:
            continue
        target.sudo().update_field_translations(fname, kept)
_MOVE_TYPE_TO_JOURNAL_TYPE = {
    "in_invoice": "purchase",
    "in_refund": "purchase",
    "in_receipt": "purchase",
    "out_invoice": "sale",
    "out_refund": "sale",
    "entry": "general",
}


def _get_xml_tree_for_file(env, fname: str, raw_content, mimetype: str):
    """Read the XML tree of a file from its name, raw content and MIME type."""
    raw_bytes = raw_content
    if hasattr(raw_bytes, "content"):
        raw_bytes = raw_bytes.content
    if isinstance(raw_bytes, str):
        raw_bytes = raw_bytes.encode("utf-8", errors="ignore")
    mimetype = (mimetype or "").lower()
    name = (fname or "").lower()
    is_xml = (
        mimetype.endswith("/xml")
        or "xml" in mimetype
        or name.endswith(".xml")
    )
    if not is_xml or not raw_bytes:
        return None
    try:
        return ET.fromstring(raw_bytes.lstrip())
    except ET.ParseError:
        return None


def _get_xml_embedded_attachment_nodes(tree_root) -> list:
    """Return the embedded attachment nodes of an XML tree (embedded payloads only)."""
    if tree_root is None:
        return []
    return [
        elem
        for elem in tree_root.iter()
        if elem.tag.rsplit("}", 1)[-1] in _XML_PDF_TAGS and elem.text
    ]


def extract_embedded_pdf_bytes(env=None, raw_payload=None, fname="", mimetype="") -> bytes:
    """Return decoded PDF bytes stored inside a UBL/XML attachment payload, or empty bytes."""
    if env is None:
        # Backward-compatible call style: extract_embedded_pdf_bytes(raw_payload)
        raw_payload = raw_payload if raw_payload is not None else fname
        fname = ""
        mimetype = ""
        tree_root = None
        if not raw_payload:
            return b""
        if isinstance(raw_payload, str):
            try:
                raw_bytes = base64.b64decode(raw_payload)
            except (binascii.Error, ValueError):
                raw_bytes = raw_payload.encode("utf-8", errors="ignore")
        else:
            raw_bytes = bytes(raw_payload)
        stripped = raw_bytes.lstrip()
        if not stripped.startswith(b"<"):
            return b""
        try:
            tree_root = ET.fromstring(stripped)
        except ET.ParseError:
            return b""
    else:
        tree_root = _get_xml_tree_for_file(env, fname, raw_payload, mimetype)
    for elem in _get_xml_embedded_attachment_nodes(tree_root):
        compact = "".join(elem.text.split())
        if len(compact) < 8:
            continue
        try:
            decoded = base64.b64decode(compact, validate=False)
        except (binascii.Error, ValueError):
            continue
        if decoded.startswith(b"%PDF-"):
            return decoded
    return b""


def _ensure_xmlid_folder(env, module: str, name: str, vals: dict):
    """Fetch an existing folder by external ID or create it idempotently."""
    full_ref = f"{module}.{name}"
    existing = env.ref(full_ref, raise_if_not_found=False)
    if existing and existing.exists():
        return existing
    search_dom = [
        ("type", "=", "folder"),
        ("name", "=", vals["name"]),
        ("folder_id", "=", vals.get("folder_id") or False),
    ]
    found = env[_DOC_MODEL].sudo().with_context(active_test=False).search(search_dom, limit=1)
    if not found:
        found = env[_DOC_MODEL].sudo().with_context(documents_skip_audit=True).create(vals)
    env["ir.model.data"].sudo().create(
        {
            "module": module,
            "name": name,
            "model": _DOC_MODEL,
            "res_id": found.id,
            "noupdate": True,
        }
    )
    return found


def _build_records_window_action(env, records, title: str) -> dict:
    """Open a form for one created accounting record or a list/kanban/form view for several."""
    base_action = {
        "type": "ir.actions.act_window",
        "name": title,
        "res_model": records._name,
        "domain": [("id", "in", records.ids)],
        "context": dict(env.context),
    }
    if len(records) == 1:
        base_action.update(
            {
                "view_mode": "form",
                "views": [(False, "form")],
                "res_id": records.id,
            }
        )
    else:
        base_action.update(
            {
                "view_mode": "list,kanban,form",
                "views": [(False, "list"), (False, "kanban"), (False, "form")],
            }
        )
    return base_action


class HubAccountDocument(models.Model):
    _inherit = _DOC_MODEL

    def _copy_translations(self, source):
        """Copy document field translations for installed languages plus English."""
        copy_translations(self.env, source, self, ["name"])
        return True

    has_embedded_pdf = of.Boolean(
        string="Contains Embedded PDF",
        compute="_compute_has_embedded_pdf",
        store=True,
    )
    account_setting_ids = of.One2many(
        comodel_name="documents.account.folder.setting",
        inverse_name="folder_id",
        string="Journal Sync Rules",
    )

    def _extract_pdf_from_xml(self) -> bytes:
        self.ensure_one()
        if not self.attachment_id:
            return b""
        att = self.attachment_id.sudo()
        return extract_embedded_pdf_bytes(
            self.env,
            raw_payload=att.raw,
            fname=att.name or self.name or "",
            mimetype=att.mimetype or "",
        )

    @api.depends("checksum", "attachment_id", "mimetype")
    def _compute_has_embedded_pdf(self) -> None:
        for rec in self:
            found_pdf = bool(rec.type == "binary" and rec._extract_pdf_from_xml())
            rec.has_embedded_pdf = found_pdf
            if found_pdf and not rec.thumbnail:
                rec._compute_thumbnail()

    def _compute_thumbnail(self) -> None:
        for rec in self:
            if rec.has_embedded_pdf and not rec.thumbnail:
                rec.thumbnail_status = "client_generated"

    def _get_protected_journal_folder_ids(self) -> set[int]:
        rows = self.env["documents.account.folder.setting"].sudo().search([])
        allowed_companies = set(self.env.companies.ids)
        is_mgr = self.env.su or self.env.user.has_group("documents.group_documents_manager")
        result = set()
        for row in rows:
            if not is_mgr or (row.company_id and row.company_id.id not in allowed_companies):
                result.add(row.folder_id.id)
        return result

    @api.depends("type", "account_setting_ids.company_id")
    def _compute_is_protected(self) -> None:
        super()._compute_is_protected()
        locked_ids = self._get_protected_journal_folder_ids()
        for rec in self:
            if rec.id in locked_ids:
                rec.is_protected = True

    def _search_is_protected(self, operator, value):
        base_dom = super()._search_is_protected(operator, value)
        locked_ids = list(self._get_protected_journal_folder_ids())
        if not locked_ids:
            return base_dom
        want_true = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        if want_true:
            return ["|", ("id", "in", locked_ids)] + list(base_dom)
        return ["&", ("id", "not in", locked_ids)] + list(base_dom)

    def _is_parent_company_accounting_folder(self) -> bool:
        self.ensure_one()
        if not self.company_id:
            return False
        active_co = self.env.company
        if self.company_id.id == active_co.id:
            return True
        if self.company_id not in active_co.parent_ids:
            return False
        return bool(
            self.account_setting_ids.sudo()
            or self.company_id.sudo().account_folder_id.id == self.id
        )

    @api.depends("company_id", "account_setting_ids")
    def _compute_is_company_allowed(self) -> None:
        super()._compute_is_company_allowed()
        for rec in self:
            if not rec.is_company_allowed and rec._is_parent_company_accounting_folder():
                rec.is_company_allowed = True

    def _search_is_company_allowed(self, operator, value):
        ancestor_ids = self.env.company.parent_ids.ids
        allowed = list(set(self.env.companies.ids) | set(ancestor_ids))
        want_true = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        if want_true:
            return ["|", ("company_id", "=", False), ("company_id", "in", allowed)]
        return [("company_id", "!=", False), ("company_id", "not in", allowed)]

    def _get_child_document_default_company(self) -> object:
        self.ensure_one()
        if self._is_parent_company_accounting_folder() and self.company_id != self.env.company:
            return self.env.company
        parent_company = super()._get_child_document_default_company()
        return parent_company

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("company_id") and vals.get("folder_id"):
                folder = self.sudo().browse(vals["folder_id"]).exists()
                if folder and folder._is_parent_company_accounting_folder():
                    vals["company_id"] = folder._get_child_document_default_company().id
        created = super().create(vals_list)
        return created

    def _guard_journal_sync_folders(self, verb: str) -> None:
        if self.env.su or self.env.context.get("documents_account_bypass_guard"):
            return
        locked_ids = self._get_protected_journal_folder_ids()
        blocked = self.filtered(lambda d: d.id in locked_ids)
        if blocked:
            raise AccessError(
                self.env._(
                    "Only a Documents Administrator inside the matching company may %(verb)s "
                    "synchronized journal folder '%(name)s'.",
                    verb=verb,
                    name=blocked[:1].name,
                )
            )

    def write(self, vals):
        self._guard_journal_sync_folders("modify")
        result = super().write(vals)
        return result

    def unlink(self):
        self._guard_journal_sync_folders("delete")
        result = super().unlink()
        return result

    def _get_no_unlink_domain(self) -> list:
        parent_dom = super()._get_no_unlink_domain()
        return ["|", ("account_setting_ids", "!=", False)] + list(parent_dom)

    @api.model
    def _get_base_server_actions_domain(self) -> list:
        base_dom = list(super()._get_base_server_actions_domain())
        base_dom.extend(
            [
                "|",
                ("documents_account_journal_id", "=", False),
                ("documents_account_journal_id.company_id", "=", self.env.company.id),
            ]
        )
        return base_dom

    @api.model
    def _ensure_account_documents_exist(self) -> None:
        """Ensure Finance root folder plus Taxes, Annual Closing, and current-year folders exist."""
        finance = self.env.ref("documents.document_finance_folder", raise_if_not_found=False)
        if not finance or not finance.exists():
            finance = _ensure_xmlid_folder(
                self.env,
                "documents",
                "document_finance_folder",
                {
                    "name": "Finance",
                    "type": "folder",
                    "access_internal": "edit",
                    "access_via_link": "none",
                    "sequence": 30,
                    "owner_id": False,
                },
            )
        if not self.env.ref("documents_account.document_finance_folder", raise_if_not_found=False):
            self.env["ir.model.data"].sudo().create(
                {
                    "module": "documents_account",
                    "name": "document_finance_folder",
                    "model": _DOC_MODEL,
                    "res_id": finance.id,
                    "noupdate": True,
                }
            )
        _ensure_xmlid_folder(
            self.env,
            "documents_account",
            "document_finance_taxes_folder",
            {
                "name": "Taxes",
                "type": "folder",
                "folder_id": finance.id,
                "access_internal": "edit",
                "access_via_link": "none",
                "sequence": 60,
                "owner_id": False,
            },
        )
        annual = _ensure_xmlid_folder(
            self.env,
            "documents_account",
            "document_finance_annual_closing_folder",
            {
                "name": "Annual Closing",
                "type": "folder",
                "folder_id": finance.id,
                "access_internal": "edit",
                "access_via_link": "none",
                "sequence": 70,
                "owner_id": False,
            },
        )
        year_label = str(date.today().year)
        _ensure_xmlid_folder(
            self.env,
            "documents_account",
            "document_finance_annual_closing_year_current_folder",
            {
                "name": year_label,
                "type": "folder",
                "folder_id": annual.id,
                "access_internal": "edit",
                "access_via_link": "none",
                "sequence": 10,
                "owner_id": False,
            },
        )
        return finance

    def _validate_binary_accounting_selection(self) -> None:
        if any(rec.type == "folder" or rec.shortcut_document_id for rec in self):
            raise UserError(
                self.env._(
                    "Accounting entries can only be generated from regular file documents, "
                    "not from folders or shortcuts."
                )
            )

    def _resolve_target_journal(self, journal_type: str, journal_id=None):
        Journal = self.env["account.journal"]
        if journal_id:
            return journal_id if hasattr(journal_id, "id") else Journal.browse(int(journal_id))
        found = Journal.search(
            [("company_id", "=", self.env.company.id), ("type", "=", journal_type)],
            order="sequence asc, id asc",
            limit=1,
        )
        if not found:
            raise UserError(
                self.env._(
                    "No %(jtype)s journal is configured for company '%(company)s'.",
                    jtype=journal_type,
                    company=self.env.company.display_name,
                )
            )
        return found

    def account_create_account_move(self, move_type: str = "in_invoice", journal_id=None) -> dict:
        self._validate_binary_accounting_selection()
        journal_type = _MOVE_TYPE_TO_JOURNAL_TYPE.get(move_type, "general")
        journal = self._resolve_target_journal(journal_type, journal_id=journal_id)
        moves = self.env["account.move"]
        for doc in self:
            if doc.res_model == "account.move" and doc.res_id:
                existing = self.env["account.move"].browse(doc.res_id).exists()
                if existing:
                    moves |= existing
                    continue
            move_vals = {
                "move_type": move_type,
                "journal_id": journal.id,
                "company_id": journal.company_id.id,
            }
            if doc.partner_id:
                move_vals["partner_id"] = doc.partner_id.id
                if (
                    move_type in ("in_invoice", "in_refund", "in_receipt")
                    and "property_purchase_currency_id" in doc.partner_id._fields
                ):
                    sup_curr = doc.partner_id.property_purchase_currency_id
                    if sup_curr:
                        move_vals["currency_id"] = sup_curr.id
            move = self.env["account.move"].with_context(no_document=True).create(move_vals)
            if doc.attachment_id:
                att_sudo = doc.attachment_id.sudo()
                if doc.name and att_sudo.name != doc.name:
                    att_sudo.with_context(no_document=True).write({"name": doc.name})
                doc.attachment_id.sudo().with_context(no_document=True).write(
                    {"res_model": "account.move", "res_id": move.id}
                )
                move.with_context(no_document=True).write(
                    {"message_main_attachment_id": doc.attachment_id.id}
                )
                doc.attachment_id._account_update_or_create_documents(move)
            else:
                doc.with_context(documents_account_bypass_guard=True).write(
                    {"res_model": "account.move", "res_id": move.id}
                )
            moves |= move
        return _build_records_window_action(self.env, moves, self.env._("Journal Entries"))

    def account_create_account_bank_statement(self, journal_id=None) -> dict:
        self._validate_binary_accounting_selection()
        journal = self._resolve_target_journal("bank", journal_id=journal_id)
        statements = self.env["account.bank.statement"]
        for doc in self:
            stmt = (
                self.env["account.bank.statement"]
                .with_context(no_document=True)
                .create(
                    {
                        "name": doc.name,
                        "journal_id": journal.id,
                    }
                )
            )
            if doc.attachment_id:
                doc.attachment_id.sudo().with_context(no_document=True).write(
                    {"res_model": "account.bank.statement", "res_id": stmt.id}
                )
                doc.attachment_id._account_update_or_create_documents(stmt)
            else:
                doc.with_context(documents_account_bypass_guard=True).write(
                    {"res_model": "account.bank.statement", "res_id": stmt.id}
                )
            statements |= stmt
        return _build_records_window_action(self.env, statements, self.env._("Bank Statements"))
