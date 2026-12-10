# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
import re
import uuid
from datetime import date, datetime

from odoo import _, api, models
from odoo.exceptions import UserError

_TPL_MODEL = "sign.template"
_DOC_MODEL = "documents.document"
_OPTION_MODEL = "sign.item.option"
_PARAM_KEY = "sign.spreadsheet_answers_folder_id"
_SIGN_ROOT_XMLID = "documents_sign.document_sign_folder"
_OSHEET_MIME = "application/o-spreadsheet"
_INVALID_TAB_CHARS = re.compile(r"[*?:/\\\[\]]+")
_TRUTHY_BOX = frozenset({"on", "true", "1", "yes"})


def _xl_col(idx: int) -> str:
    chars = []
    num = idx + 1
    while num > 0:
        num, rem = divmod(num - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def _safe_sheet_title(doc_name: str, doc_id: int) -> str:
    cleaned = _INVALID_TAB_CHARS.sub("-", (doc_name or "Document").strip()) or "Document"
    suffix = f" (#{doc_id})"
    return f"{cleaned[: max(1, 90 - len(suffix))]}{suffix}"


def _sort_key_signer(req_item) -> tuple:
    stamp = req_item.signing_date or req_item.write_date
    if isinstance(stamp, datetime):
        ts = stamp.timestamp()
    elif isinstance(stamp, date):
        ts = datetime(stamp.year, stamp.month, stamp.day).timestamp()
    else:
        ts = 0.0
    return (ts, req_item.id)


def _format_timestamp(req_item) -> str:
    stamp = req_item.signing_date or req_item.write_date
    if isinstance(stamp, datetime):
        return stamp.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(stamp, date):
        return stamp.isoformat()
    return ""


class SignTemplateSpreadsheetExport(models.Model):
    _inherit = _TPL_MODEL

    @api.model
    def _get_sign_answers_folder_sudo(self):
        params = self.env["ir.config_parameter"].sudo()
        doc_sudo = self.env[_DOC_MODEL].sudo().with_context(active_test=False)
        raw_id = params.get_str(_PARAM_KEY, "")
        if raw_id and raw_id.isdigit():
            existing = doc_sudo.browse(int(raw_id)).exists()
            if existing and existing.type == "folder":
                if not existing.active:
                    existing.write({"active": True, "trashed_date": False})
                return existing
        parent_root = self.env.ref(_SIGN_ROOT_XMLID, raise_if_not_found=False)
        created = doc_sudo.with_context(documents_skip_audit=True).create(
            {
                "name": _("Sign Request Answers"),
                "type": "folder",
                "folder_id": parent_root.id if parent_root else False,
                "access_internal": "view",
                "access_via_link": "none",
                "owner_id": False,
            }
        )
        params.set_str(_PARAM_KEY, str(created.id))
        return created

    def _format_sign_value(self, item, raw_value: str | bool | None) -> str:
        kind = item.type_id.item_type if item.type_id else "text"
        if kind == "checkbox":
            return "TRUE" if str(raw_value or "").strip().lower() in _TRUTHY_BOX else "FALSE"
        if kind in ("signature", "stamp", "initial"):
            return _("Signed") if raw_value else ""
        if not raw_value:
            return ""
        if kind == "selection":
            tokens = [tok.strip() for tok in str(raw_value).split(",") if tok.strip()]
            option_ids = [int(tok) for tok in tokens if tok.isdigit()]
            if option_ids:
                by_id = {
                    opt.id: opt.value
                    for opt in self.env[_OPTION_MODEL].sudo().browse(option_ids).exists()
                }
                resolved = [by_id.get(int(tok), tok) if tok.isdigit() else tok for tok in tokens]
                return ", ".join(resolved)
        return str(raw_value)

    def _prepare_initials_columns(self, initial_items, request_items) -> list[dict]:
        if not initial_items:
            return []
        ordered = initial_items.sorted(key=lambda it: (it.page, it.posY, it.posX, it.id))
        if request_items:
            all_signed = True
            for signer in request_items:
                val_map = {v.sign_item_id.id: v.value for v in signer.sign_item_value_ids}
                applicable = [
                    it
                    for it in ordered
                    if not it.responsible_id or it.responsible_id.id == signer.role_id.id
                ]
                for it in applicable or ordered:
                    if not val_map.get(it.id):
                        all_signed = False
                        break
                if not all_signed:
                    break
            if all_signed:
                return [
                    {"label": _("Initials"), "items": ordered, "grouped": True, "is_bool": False}
                ]
        columns = []
        for it in ordered:
            base_label = it.type_id.name if it.type_id else _("Initials")
            columns.append(
                {
                    "label": _("%(title)s (Page %(page)s)", title=base_label, page=it.page),
                    "items": it,
                    "grouped": False,
                    "is_bool": False,
                }
            )
        return columns

    def _compute_spreadsheet_table_for_doc(self, document, request_items) -> dict:
        active_fields = document.sign_item_ids.filtered(lambda it: it.page > 0)
        initial_fields = active_fields.filtered(lambda it: it.type_id.item_type == "initial")
        other_fields = (active_fields - initial_fields).sorted(
            key=lambda it: (it.page, it.posY, it.posX, it.id)
        )
        col_specs = [
            {"label": _("Timestamp"), "kind": "timestamp", "is_bool": False},
            {"label": _("Signer"), "kind": "signer", "is_bool": False},
        ]
        for init_col in self._prepare_initials_columns(initial_fields, request_items):
            col_specs.append({"kind": "initial", **init_col})
        for field_item in other_fields:
            col_title = field_item.name or (
                field_item.type_id.name if field_item.type_id else _("Field")
            )
            col_specs.append(
                {
                    "kind": "field",
                    "label": col_title,
                    "item": field_item,
                    "is_bool": bool(
                        field_item.type_id and field_item.type_id.item_type == "checkbox"
                    ),
                }
            )

        sorted_signers = sorted(request_items, key=_sort_key_signer, reverse=True)
        cells: dict[str, str] = {}
        styles: dict[str, int] = {}
        cols_meta: dict[str, dict] = {}
        validations: list[dict] = []

        for col_idx, spec in enumerate(col_specs):
            letter = _xl_col(col_idx)
            cells[f"{letter}1"] = str(spec["label"])
            styles[f"{letter}1"] = 1
            cols_meta[str(col_idx)] = {"size": 170 if col_idx < 2 else 155}
            if spec["is_bool"] and sorted_signers:
                validations.append(
                    {
                        "id": str(uuid.uuid4()),
                        "ranges": [f"{letter}2:{letter}{len(sorted_signers) + 1}"],
                        "criterion": {"type": "isBoolean", "values": []},
                        "isBlocking": False,
                    }
                )

        for row_offset, signer in enumerate(sorted_signers, start=2):
            value_by_item = {row.sign_item_id.id: row.value for row in signer.sign_item_value_ids}
            signer_label = (
                (signer.partner_id.name if signer.partner_id else "")
                or signer.signer_email
                or _("Signer")
            )
            for col_idx, spec in enumerate(col_specs):
                letter = _xl_col(col_idx)
                kind = spec["kind"]
                if kind == "timestamp":
                    rendered = _format_timestamp(signer)
                elif kind == "signer":
                    rendered = signer_label
                elif kind == "initial":
                    items_group = spec["items"]
                    filled = any(value_by_item.get(it.id) for it in items_group)
                    rendered = _("Signed") if filled else ""
                else:
                    target_item = spec["item"]
                    rendered = self._format_sign_value(
                        target_item, value_by_item.get(target_item.id)
                    )
                if rendered != "":
                    cells[f"{letter}{row_offset}"] = rendered

        return {
            "id": str(uuid.uuid4()),
            "name": _safe_sheet_title(document.name, document.id),
            "colNumber": max(26, len(col_specs) + 2),
            "rowNumber": max(100, len(sorted_signers) + 20),
            "rows": {"0": {"size": 28}},
            "cols": cols_meta,
            "merges": [],
            "cells": cells,
            "styles": styles,
            "formats": {},
            "borders": {},
            "conditionalFormats": [],
            "figures": [],
            "tables": [],
            "dataValidationRules": validations,
            "panes": {"xSplit": 0, "ySplit": 1},
            "isVisible": True,
        }

    def _build_spreadsheet_data(self, sign_requests=None) -> dict:
        self.ensure_one()
        requests = (
            sign_requests
            if sign_requests is not None
            else self.sign_request_ids.filtered(lambda req: req.state == "signed")
        )
        completed_signers = requests.mapped("request_item_ids").filtered(
            lambda ri: ri.state == "completed"
        )
        if not completed_signers:
            completed_signers = requests.mapped("request_item_ids")
        docs = self.document_ids.sorted(key=lambda d: (d.sequence, d.id))
        sheets = [self._compute_spreadsheet_table_for_doc(doc, completed_signers) for doc in docs]
        locale = self.env["res.lang"]._get_user_spreadsheet_locale()
        return {
            "version": "19.1.0",
            "revisionId": "START_REVISION",
            "settings": {"locale": locale},
            "styles": {"1": {"bold": True, "fillColor": "#F3F4F6"}},
            "formats": {},
            "borders": {},
            "sheets": sheets,
        }

    def action_sign_template_open_linked_spreadsheet(self) -> dict:
        self.ensure_one()
        signed_reqs = self.sign_request_ids.filtered(lambda req: req.state == "signed")
        if not signed_reqs:
            raise UserError(_("This signature template does not have any signed requests yet."))
        workbook = self._build_spreadsheet_data(sign_requests=signed_reqs)
        folder = self._get_sign_answers_folder_sudo()
        document = self.env[_DOC_MODEL].create(
            {
                "name": _("%s - Answers", self.name),
                "type": "binary",
                "handler": "spreadsheet",
                "mimetype": _OSHEET_MIME,
                "folder_id": folder.id,
                "owner_id": False,
                "spreadsheet_data": json.dumps(workbook),
            }
        )
        return document.action_open_spreadsheet()
