# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import hmac
import io
import json
import mimetypes
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET

from odoo import Command, _, api, models
from odoo import fields as of
from odoo.addons.spreadsheet.utils.helpers import DEFAULT_SHEET_ID
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import BinaryBytes

_DOC_MODEL = "documents.document"
_ACCESS_MODEL = "documents.access"
_ATT_MODEL = "ir.attachment"
_CONTRIB_MODEL = "spreadsheet.contributor"
_OSHEET_MIME = "application/o-spreadsheet"
_XLSX_MIMES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/wps-office.xlsx",
    }
)
_SHEET_HANDLERS = ("spreadsheet", "frozen_spreadsheet")
_FROZEN_HANDLERS = ("frozen_folder", "frozen_spreadsheet")
_PRESENCE_AND_SNAPSHOT = frozenset({"CLIENT_JOINED", "CLIENT_LEFT", "CLIENT_MOVED", "SNAPSHOT"})
_MAX_XLSX_ENTRIES = 1000
_MAX_XLSX_BYTES = 50 * 1024 * 1024
_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"})
_MEDIA_PREFIX = "xl/media/image"
_WORKSHEET_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
_WORKSHEET_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
_TRAILING_XLSX_RE = re.compile(r"\.xlsx$", re.IGNORECASE)
_TRAILING_CSV_RE = re.compile(r"\.csv$", re.IGNORECASE)
_OOXML_ALLOWED_RE = re.compile(
    r"^(?:\[Content_Types\]\.xml|_rels/\.rels|docProps/[^/]+\.xml|"
    r"xl/(?:[A-Za-z0-9_.\-/]+)\.(?:xml|rels))$",
    re.IGNORECASE,
)
# Single shared list of XML-like OOXML entries (workbook XML and relationship files),
# used by both the extraction filter and the text-decoding branch.
SUPPORTED_FILE_EXTENSION = (".xml", ".rels")


def _extract_bytes(payload) -> bytes:
    """Normalize Odoo binary field payloads (BinaryBytes, bytes, or base64/text str)."""
    if not payload:
        return b""
    if hasattr(payload, "content"):
        return bytes(payload.content or b"")
    if isinstance(payload, (bytes, bytearray, memoryview)):
        raw = bytes(payload)
        if raw.lstrip().startswith((b"{", b"[", b"PK\x03\x04")):
            return raw
        try:
            decoded = base64.b64decode(raw, validate=True)
            if decoded.lstrip().startswith((b"{", b"[", b"PK\x03\x04")):
                return decoded
        except Exception:
            pass
        return raw
    if isinstance(payload, str):
        stripped = payload.lstrip()
        if stripped.startswith(("{", "[")):
            return payload.encode("utf-8")
        try:
            return base64.b64decode(payload, validate=True)
        except Exception:
            return payload.encode("utf-8")
    return b""


def _col_index_to_letters(index: int) -> str:
    """Convert a 0-based column number into Excel letters (0 -> A, 26 -> AA)."""
    letters = []
    current = index + 1
    while current > 0:
        current, rem = divmod(current - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def _image_dimensions(raw_img: bytes) -> dict[str, int]:
    """Read pixel width and height when Pillow can open the image."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw_img)) as opened:
            width, height = opened.size
            return {"width": int(width), "height": int(height)}
    except Exception:
        return {"width": 160, "height": 120}


def _normalize_zip_member(name: str) -> str:
    cleaned = name.replace("\\", "/").lstrip("/")
    normalized = posixpath.normpath(cleaned)
    if normalized in ("", ".") or normalized.startswith("../") or "/../" in normalized:
        return ""
    return normalized


def _is_whitelisted_ooxml(path: str) -> tuple[bool, bool]:
    """Return (allowed, is_image) for a normalized OOXML archive path."""
    if not path or path.endswith("/"):
        return False, False
    lower = path.lower()
    if lower.startswith(_MEDIA_PREFIX):
        ext = posixpath.splitext(lower)[1]
        if ext in _IMAGE_EXTS:
            return True, True
        return False, False
    if _OOXML_ALLOWED_RE.match(path) and lower.endswith(SUPPORTED_FILE_EXTENSION):
        return True, False
    return False, False


def _count_content_types_sheets(xml_text: str) -> int:
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError:
        return 0
    total = 0
    for node in root.iter():
        if node.tag.endswith("Override") and node.attrib.get("ContentType") == _WORKSHEET_CT:
            total += 1
    return total


def _count_workbook_rel_sheets(xml_text: str) -> int:
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError:
        return 0
    total = 0
    for node in root.iter():
        if node.tag.endswith("Relationship") and node.attrib.get("Type") == _WORKSHEET_REL:
            total += 1
    return total


class DocumentSpreadsheetBridge(models.Model):
    _name = _DOC_MODEL
    _inherit = [_DOC_MODEL, "spreadsheet.mixin"]

    _frozen_spreadsheet_access_via_link_access_internal = models.Constraint(
        "CHECK (handler != 'frozen_spreadsheet' OR "
        "(access_via_link != 'edit' AND access_internal != 'edit'))",
        "Frozen spreadsheet snapshots are immutable and cannot grant editor rights.",
    )

    handler = of.Selection(
        selection=[
            ("spreadsheet", "Spreadsheet"),
            ("frozen_folder", "Frozen Spreadsheets"),
            ("frozen_spreadsheet", "Frozen Spreadsheet"),
        ],
        ondelete={
            "spreadsheet": "cascade",
            "frozen_folder": "cascade",
            "frozen_spreadsheet": "cascade",
        },
        string="Handler",
        index=True,
        copy=True,
    )
    spreadsheet_binary_data = of.Binary(
        compute="_compute_spreadsheet_binary_data",
        inverse="_inverse_spreadsheet_binary_data",
        default=False,
        string="Spreadsheet Payload",
        store=False,
    )
    spreadsheet_data = of.Text(
        compute="_compute_spreadsheet_data",
        inverse="_inverse_spreadsheet_data",
        string="Spreadsheet JSON",
        store=False,
    )
    spreadsheet_thumbnail_checksum = of.Char(
        compute="_compute_spreadsheet_thumbnail_checksum",
        string="Spreadsheet Thumbnail Checksum",
    )
    excel_export = of.Binary(string="Frozen Excel Archive", attachment=True, copy=False)
    spreadsheet_image_ids = of.Many2many(
        _ATT_MODEL,
        relation="documents_document_spreadsheet_image_rel",
        column1="document_id",
        column2="attachment_id",
        bypass_search_access=True,
        string="Embedded Spreadsheet Images",
    )
    is_shared_externally = of.Boolean(
        compute="_compute_is_shared_externally",
        string="Externally Shared",
    )

    # ------------------------------------------------------------------
    # Field Computations & Constraints
    # ------------------------------------------------------------------

    @api.depends("raw", "handler", "attachment_id")
    def _compute_spreadsheet_binary_data(self) -> None:
        for rec in self:
            if rec.handler in _SHEET_HANDLERS and rec.attachment_id:
                raw_bytes = _extract_bytes(rec.sudo().attachment_id.raw)
                rec.spreadsheet_binary_data = BinaryBytes(raw_bytes) if raw_bytes else False
            else:
                rec.spreadsheet_binary_data = False

    def _inverse_spreadsheet_binary_data(self) -> None:
        att_env = self.env[_ATT_MODEL].sudo()
        skip_empty = bool(self.env.context.get("_ds_skip_empty_inverse"))
        for rec in self:
            if rec.handler not in _SHEET_HANDLERS:
                continue
            if skip_empty and not rec.spreadsheet_binary_data and rec.attachment_id:
                continue
            raw_bytes = _extract_bytes(rec.spreadsheet_binary_data) or b"{}"
            if rec.attachment_id:
                rec.attachment_id.sudo().write({"raw": raw_bytes, "mimetype": _OSHEET_MIME})
            else:
                att = att_env.create(
                    {
                        "name": rec.name or _("Untitled spreadsheet"),
                        "type": "binary",
                        "raw": raw_bytes,
                        "mimetype": _OSHEET_MIME,
                        "res_model": _DOC_MODEL,
                        "res_id": rec.id,
                    }
                )
                rec.sudo().with_context(skip_sheet_contrib=True).write({"attachment_id": att.id})

    @api.depends("spreadsheet_binary_data", "raw", "attachment_id", "handler")
    def _compute_spreadsheet_data(self) -> None:
        for rec in self:
            if rec.handler in _SHEET_HANDLERS and rec.attachment_id:
                raw_bytes = _extract_bytes(rec.sudo().attachment_id.raw)
                rec.spreadsheet_data = (
                    raw_bytes.decode("utf-8", errors="replace") if raw_bytes else False
                )
            else:
                rec.spreadsheet_data = False

    def _inverse_spreadsheet_data(self) -> None:
        for rec in self:
            if rec.handler not in _SHEET_HANDLERS:
                continue
            text = rec.spreadsheet_data
            raw_bytes = text.encode("utf-8") if isinstance(text, str) and text else b"{}"
            rec.spreadsheet_binary_data = BinaryBytes(raw_bytes)

    @api.depends_context("uid")
    def _compute_spreadsheet_thumbnail_checksum(self) -> None:
        sheet_ids = [rec.id for rec in self if rec.id and rec.handler in _SHEET_HANDLERS]
        user_map: dict[int, str] = {}
        fallback_map: dict[int, str] = {}
        if sheet_ids:
            thumbs = (
                self.env[_ATT_MODEL]
                .sudo()
                .search(
                    [
                        ("res_field", "=", "display_thumbnail"),
                        ("res_model", "=", _DOC_MODEL),
                        ("res_id", "in", sheet_ids),
                    ],
                    order="write_date desc, id desc",
                )
            )
            uid = self.env.uid
            for att in thumbs:
                if att.create_uid.id == uid and att.res_id not in user_map:
                    user_map[att.res_id] = att.checksum or str(att.id)
                if att.res_id not in fallback_map:
                    fallback_map[att.res_id] = att.checksum or str(att.id)
        for rec in self:
            if rec.handler == "spreadsheet":
                rec.spreadsheet_thumbnail_checksum = user_map.get(rec.id, False)
            elif rec.handler == "frozen_spreadsheet":
                rec.spreadsheet_thumbnail_checksum = (
                    user_map.get(rec.id) or fallback_map.get(rec.id) or False
                )
            else:
                rec.spreadsheet_thumbnail_checksum = False

    @api.depends(
        "access_via_link",
        "access_ids.expiration_date",
        "access_ids.partner_id.user_ids.share",
        "access_ids.partner_id.user_ids.active",
        "access_ids.group_id.user_ids.share",
        "access_ids.group_id.user_ids.active",
    )
    def _compute_is_shared_externally(self) -> None:
        now = of.Datetime.now()
        for rec in self:
            if rec.access_via_link and rec.access_via_link != "none":
                rec.is_shared_externally = True
                continue
            external_grant = False
            for grant in rec.sudo().access_ids:
                if grant.expiration_date and grant.expiration_date <= now:
                    continue
                if grant.partner_id and any(
                    u.active and u.share for u in grant.partner_id.user_ids
                ):
                    external_grant = True
                    break
                if grant.group_id and any(u.active and u.share for u in grant.group_id.user_ids):
                    external_grant = True
                    break
            rec.is_shared_externally = external_grant

    @api.constrains("owner_id", "handler")
    def _check_owner_is_internal_user(self) -> None:
        for rec in self:
            if rec.handler in _SHEET_HANDLERS and rec.owner_id and rec.owner_id.share:
                raise AccessError(
                    _("External portal users cannot be assigned as the owner of a spreadsheet.")
                )

    @api.constrains("spreadsheet_binary_data", "handler")
    def _check_spreadsheet_data(self) -> None:
        sheets = self.filtered(lambda d: d.handler in _SHEET_HANDLERS)
        if sheets:
            super(DocumentSpreadsheetBridge, sheets)._check_spreadsheet_data()

    # ------------------------------------------------------------------
    # Base Documents Hook Overrides
    # ------------------------------------------------------------------

    def _compute_file_extension(self) -> None:
        super()._compute_file_extension()
        for rec in self:
            if rec.handler in _SHEET_HANDLERS:
                rec.file_extension = False

    def _compute_thumbnail(self) -> bool:
        regular = self.filtered(lambda d: d.handler not in _SHEET_HANDLERS)
        if not regular:
            return False
        return super(DocumentSpreadsheetBridge, regular)._compute_thumbnail()

    def _has_versioning(self) -> bool:
        self.ensure_one()
        if self.handler in _SHEET_HANDLERS:
            return False
        return super()._has_versioning()

    def _get_shortcuts_copy_fields(self) -> list[str]:
        fields_list = list(super()._get_shortcuts_copy_fields())
        if "handler" not in fields_list:
            fields_list.append("handler")
        return fields_list

    def _get_access_update_domain(self) -> list:
        base = list(super()._get_access_update_domain())
        explicit_ids = self.ids
        base.extend(
            ["|", ("handler", "not in", list(_FROZEN_HANDLERS)), ("id", "in", explicit_ids)]
        )
        return base

    def _get_spreadsheet_data_hash(self) -> str | bool:
        self.ensure_one()
        if self.handler == "spreadsheet" and self.attachment_id:
            return self.attachment_id.checksum or False
        return False

    def _get_writable_rec_name_field(self) -> str:
        return "name"

    def _get_writable_record_name_field(self) -> str:
        return "name"

    def _calc_access_url(self) -> None:
        super()._calc_access_url()
        for rec in self:
            if rec.handler in _SHEET_HANDLERS:
                token = rec.access_token or rec.document_token or ""
                if token:
                    rec.access_url = f"{rec.sudo().get_base_url()}/odoo/spreadsheet/{token}"

    # ------------------------------------------------------------------
    # CRUD Lifecycle
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        folder_env = self.env[_DOC_MODEL].sudo()
        prepared: list[dict] = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            handler = vals.get("handler")
            if vals.get("folder_id") and "company_id" not in vals:
                parent_folder = folder_env.browse(vals["folder_id"]).exists()
                if parent_folder and parent_folder.company_id:
                    vals["company_id"] = parent_folder.company_id.id
            if handler in _SHEET_HANDLERS:
                vals.setdefault("type", "binary")
                vals["mimetype"] = _OSHEET_MIME
                has_payload = any(
                    vals.get(key)
                    for key in (
                        "attachment_id",
                        "raw",
                        "spreadsheet_binary_data",
                        "spreadsheet_data",
                    )
                )
                if not has_payload:
                    vals["raw"] = b"{}"
                elif vals.get("spreadsheet_data") and not vals.get("attachment_id"):
                    text_val = vals.pop("spreadsheet_data")
                    vals["raw"] = text_val.encode("utf-8") if isinstance(text_val, str) else b"{}"
                elif vals.get("spreadsheet_binary_data") and not vals.get("attachment_id"):
                    vals["raw"] = _extract_bytes(vals.pop("spreadsheet_binary_data")) or b"{}"
            prepared.append(vals)

        records = super(
            DocumentSpreadsheetBridge, self.with_context(_ds_skip_empty_inverse=True)
        ).create(prepared)
        records.invalidate_recordset(["spreadsheet_binary_data", "spreadsheet_data"])
        live_docs = records.filtered(lambda d: d.handler == "spreadsheet")
        if (
            live_docs
            and not self.env.context.get("skip_sheet_contrib")
            and self._is_internal_user()
        ):
            self.env[_CONTRIB_MODEL]._update(live_docs, self.env.user)
        for rec in records.filtered(lambda d: d.handler in _SHEET_HANDLERS):
            if rec.attachment_id and rec.attachment_id.mimetype != _OSHEET_MIME:
                rec.attachment_id.sudo().write({"mimetype": _OSHEET_MIME})
            if rec.file_extension:
                rec.file_extension = False
            rec.is_multipage = rec._get_is_multipage()
        return records

    def write(self, vals: dict) -> bool:
        updates = dict(vals)
        if "mimetype" in updates and "handler" not in updates:
            if updates["mimetype"] != _OSHEET_MIME:
                updates["handler"] = False
        result = super().write(updates)
        if any(k in updates for k in ("spreadsheet_data", "spreadsheet_binary_data", "raw")):
            sheets = self.filtered(lambda d: d.handler == "spreadsheet")
            if (
                sheets
                and not self.env.context.get("skip_sheet_contrib")
                and self._is_internal_user()
            ):
                self.env[_CONTRIB_MODEL]._update(sheets, self.env.user)
            for rec in self.filtered(lambda d: d.handler in _SHEET_HANDLERS):
                multi = rec._get_is_multipage()
                if rec.is_multipage != multi:
                    super(DocumentSpreadsheetBridge, rec).write({"is_multipage": multi})
        return result

    def copy(self, default: dict | None = None):
        overrides = dict(default or {})
        if (
            len(self) == 1
            and self.handler in _SHEET_HANDLERS
            and "folder_id" not in overrides
            and self.folder_id
            and self.folder_id.user_permission != "edit"
        ):
            overrides["folder_id"] = False
            overrides["owner_id"] = self.env.uid
        return super().copy(default=overrides)

    # ------------------------------------------------------------------
    # Collaborative Access, Metadata & Messaging
    # ------------------------------------------------------------------

    def _check_spreadsheet_share_access(
        self, operation: str, access_token: str | None = None
    ) -> bool:
        self.ensure_one()
        if self.handler == "frozen_spreadsheet" and operation == "write" and not self.env.su:
            raise AccessError(_("Frozen spreadsheet snapshots are read-only."))
        if not access_token:
            return False
        stored = self.sudo().access_token or ""
        if not stored or not hmac.compare_digest(str(stored), str(access_token)):
            return False
        if not self.sudo().active:
            return False
        link_role = self.sudo().access_via_link
        if operation == "write":
            return link_role == "edit" and self.handler == "spreadsheet"
        return link_role in ("view", "edit")

    def _check_spreadsheet_share(self, operation: str, access_token: str | None = None) -> bool:
        return self._check_spreadsheet_share_access(operation, access_token=access_token)

    def _check_collaborative_spreadsheet_access(
        self, operation: str, access_token: str | None = None
    ) -> bool:
        self.ensure_one()
        if self.handler == "frozen_spreadsheet" and operation == "write" and not self.env.su:
            raise AccessError(_("Frozen spreadsheet snapshots are read-only."))
        if access_token and self._check_spreadsheet_share_access(operation, access_token):
            return True
        if not self.env.user._is_public():
            perm = self.with_user(self.env.user).user_permission
            if operation == "read" and perm in ("view", "edit"):
                return True
            if operation == "write" and perm == "edit" and self.handler == "spreadsheet":
                return True
        return super()._check_collaborative_spreadsheet_access(operation, access_token=access_token)

    def _get_spreadsheet_metadata(self, access_token: str | None = None) -> dict:
        self.ensure_one()
        if self.sudo().handler not in _SHEET_HANDLERS:
            raise ValidationError(_("The requested spreadsheet record does not exist."))
        if self.sudo().handler == "spreadsheet" and self._is_internal_user():
            self.env[_CONTRIB_MODEL]._update(self, self.env.user)
        payload = super()._get_spreadsheet_metadata(access_token=access_token)
        rec_sudo = self.sudo()
        is_archived = not rec_sudo.active
        is_frozen = rec_sudo.handler == "frozen_spreadsheet"
        if is_archived or is_frozen:
            payload["has_write_access"] = False
        parent = rec_sudo.folder_id
        copy_in_my_drive = bool(
            parent and parent.with_user(self.env.user).user_permission != "edit"
        )
        delay_days = max(
            1,
            self.env["ir.config_parameter"].sudo().get_int("documents.deletion_delay", 30) or 30,
        )
        payload.update(
            {
                "handler": rec_sudo.handler,
                "access_url": self.access_url or "",
                "access_token": rec_sudo.access_token or "",
                "is_favorited": bool(self.is_favorited),
                "is_archived": is_archived,
                "folder_id": parent.id or False,
                "copy_in_my_drive": copy_in_my_drive,
                "is_shared_externally": bool(rec_sudo.is_shared_externally),
                "deletion_delay": delay_days,
                "can_unarchive": bool(
                    is_archived
                    and self._is_internal_user()
                    and self.with_user(self.env.user).user_permission == "edit"
                ),
            }
        )
        return payload

    def _get_serialized_spreadsheet_data_body(self, access_token: str | None = None) -> str:
        self.ensure_one()
        if self.sudo().handler == "spreadsheet" and self._is_internal_user():
            self.env[_CONTRIB_MODEL]._update(self, self.env.user)
        return super()._get_serialized_spreadsheet_data_body(access_token=access_token)

    def _dispatch_spreadsheet_message(self, message: dict, access_token: str | None = None) -> bool:
        self.ensure_one()
        if self.sudo().handler == "frozen_spreadsheet":
            return False
        msg_type = message.get("type") if isinstance(message, dict) else None
        if not self.sudo().active and msg_type not in _PRESENCE_AND_SNAPSHOT:
            raise UserError(
                _("Changes cannot be saved while this spreadsheet is in Trash. Restore it first.")
            )
        dispatched = super()._dispatch_spreadsheet_message(message, access_token=access_token)
        if dispatched and msg_type not in _PRESENCE_AND_SNAPSHOT and self._is_internal_user():
            self.env[_CONTRIB_MODEL]._update(self, self.env.user)
        return dispatched

    def restore_spreadsheet_version(self, revision_id: int, spreadsheet_snapshot: dict) -> dict:
        self.ensure_one()
        if not self.sudo().active:
            raise UserError(_("Version restoration is blocked while this spreadsheet is in Trash."))
        return super().restore_spreadsheet_version(revision_id, spreadsheet_snapshot)

    # ------------------------------------------------------------------
    # Client Actions & Freezing
    # ------------------------------------------------------------------

    def action_open_spreadsheet(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "name": self.name or _("Spreadsheet"),
            "tag": "action_open_spreadsheet",
            "path": "spreadsheet",
            "target": "fullscreen",
            "params": {
                "spreadsheet_id": self.id,
                "access_token": self.sudo().access_token or "",
            },
        }

    @api.model
    def action_open_new_spreadsheet(self, vals: dict | None = None) -> dict:
        create_vals = {
            "name": _("Untitled spreadsheet"),
            "type": "binary",
            "handler": "spreadsheet",
            "mimetype": _OSHEET_MIME,
            "spreadsheet_data": json.dumps(self._empty_spreadsheet_data()),
        }
        if vals:
            create_vals.update(vals)
        record = self.create(create_vals)
        action = record.action_open_spreadsheet()
        action.setdefault("params", {})["is_new_spreadsheet"] = True
        return action

    def _find_or_create_frozen_folder_sudo(self, parent_folder):
        doc_sudo = self.env[_DOC_MODEL].sudo().with_context(active_test=False)
        domain = [
            ("handler", "=", "frozen_folder"),
            ("type", "=", "folder"),
            ("folder_id", "=", parent_folder.id if parent_folder else False),
        ]
        existing = doc_sudo.search(domain, limit=1)
        if existing:
            if not existing.active:
                existing.write({"active": True, "trashed_date": False})
            return existing
        return doc_sudo.with_context(documents_skip_audit=True).create(
            {
                "name": _("Frozen spreadsheets"),
                "type": "folder",
                "handler": "frozen_folder",
                "folder_id": parent_folder.id if parent_folder else False,
                "company_id": parent_folder.company_id.id if parent_folder else False,
                "access_internal": "none",
                "access_via_link": "none",
                "owner_id": False,
            }
        )

    def action_freeze_and_copy(self, excel_data: str, excel_files: list | None = None) -> dict:
        self.ensure_one()
        self.env[_DOC_MODEL].check_access("create")
        self.check_access("read")
        if self.handler == "frozen_spreadsheet":
            raise UserError(_("This snapshot is already frozen and cannot be frozen again."))
        parent_folder = self.folder_id
        if parent_folder and parent_folder.user_permission != "edit":
            raise AccessError(
                _(
                    "You need editor permission on folder '%s' to freeze this spreadsheet.",
                    parent_folder.name,
                )
            )
        frozen_folder = self._find_or_create_frozen_folder_sudo(parent_folder)
        stamp = of.Date.context_today(self).isoformat()
        frozen_name = _("Frozen at %(date)s: %(title)s", date=stamp, title=self.name)
        internal_role = "none" if self.access_internal == "none" else "view"
        if isinstance(excel_data, (dict, list)):
            frozen_json = json.dumps(excel_data)
        else:
            frozen_json = excel_data or self.spreadsheet_data or "{}"
        xlsx_b64 = False
        if excel_files:
            zipped = self.env["spreadsheet.mixin"]._zip_xslx_files(excel_files)
            xlsx_b64 = base64.b64encode(zipped).decode("ascii")
        copy_vals = {
            "name": frozen_name,
            "type": "binary",
            "handler": "frozen_spreadsheet",
            "folder_id": frozen_folder.id,
            "company_id": self.company_id.id or False,
            "owner_id": self.env.uid if not self.env.user.share else False,
            "access_internal": internal_role,
            "access_via_link": "view",
            "is_access_via_link_hidden": True,
            "spreadsheet_data": frozen_json,
            "excel_export": xlsx_b64,
            "thumbnail": self.thumbnail or False,
            "thumbnail_status": self.thumbnail_status,
            "tag_ids": [Command.set(self.tag_ids.ids)],
        }
        frozen_doc = (
            self.env[_DOC_MODEL]
            .sudo()
            .with_context(documents_skip_audit=True, skip_sheet_contrib=True)
            .create(copy_vals)
        )
        access_sudo = self.env[_ACCESS_MODEL].sudo()
        for grant in self.sudo().access_ids:
            access_sudo.create(
                {
                    "document_id": frozen_doc.id,
                    "partner_id": grant.partner_id.id or False,
                    "group_id": grant.group_id.id or False,
                    "role": "view",
                    "expiration_date": grant.expiration_date or False,
                }
            )
        return {
            "id": frozen_doc.id,
            "shortcut_id": False,
            "card": self.sudo()._serialize_document_card(frozen_doc),
        }

    # ------------------------------------------------------------------
    # Target Selector & Contributor Recency Ordering
    # ------------------------------------------------------------------

    @api.model
    def _get_spreadsheet_selector(self) -> dict | None:
        if not self.env.user.has_group("documents.group_documents_user"):
            return None
        return {
            "model": self._name,
            "display_name": _("Spreadsheets"),
            "sequence": 0,
            "allow_create": True,
        }

    @api.model
    def _get_spreadsheets_to_display(self, domain: list, offset: int = 0, limit: int = 9):
        full_domain = list(domain or []) + [
            ("active", "=", True),
            ("handler", "=", "spreadsheet"),
        ]
        all_candidates = self.search(full_domain)
        total = len(all_candidates)
        if not all_candidates:
            return all_candidates, 0
        contribs = (
            self.env[_CONTRIB_MODEL]
            .sudo()
            .search(
                [
                    ("user_id", "=", self.env.uid),
                    ("document_id", "in", all_candidates.ids),
                ]
            )
        )
        rank_ts = {
            row.document_id.id: row.last_update_date.timestamp()
            for row in contribs
            if row.last_update_date
        }
        ordered = all_candidates.sorted(
            key=lambda doc: (1 if doc.id in rank_ts else 0, rank_ts.get(doc.id, 0.0), doc.id),
            reverse=True,
        )
        end = offset + limit if limit else None
        return ordered[offset:end], total

    @api.readonly
    @api.model
    def get_spreadsheets(self, domain: list | None = None, offset: int = 0, limit: int = 9) -> dict:
        records, total = self._get_spreadsheets_to_display(domain or [], offset=offset, limit=limit)
        items = []
        for rec in records:
            thumb = rec.display_thumbnail
            if hasattr(thumb, "content"):
                thumb_str = base64.b64encode(thumb.content).decode("ascii")
            elif isinstance(thumb, (bytes, bytearray)):
                thumb_str = thumb.decode("ascii")
            else:
                thumb_str = thumb or False
            items.append(
                {
                    "id": rec.id,
                    "display_name": rec.display_name,
                    "display_thumbnail": thumb_str,
                }
            )
        return {"total": total, "records": items}

    @api.model
    def get_spreadsheet_creation_folders(self) -> list[dict]:
        """Return writable concrete folders for the Template Gallery destination selector."""
        folders = self.search(
            [("type", "=", "folder"), ("active", "=", True)], order="sequence asc, name asc"
        )
        result = []
        for folder in folders:
            if folder.handler == "frozen_folder":
                continue
            if folder.user_permission == "edit":
                result.append({"id": folder.id, "name": folder.name})
        return result

    @api.model
    def get_share_dialog_payload(self, document_id: int) -> dict:
        """Fetch card payload and invite options to launch DocumentsShareDialog from the editor."""
        doc = self.with_context(active_test=False).browse(int(document_id)).exists()
        if not doc:
            raise ValidationError(_("The requested document does not exist."))
        doc.check_access("read")
        partners = self.env["res.partner"].search([], order="name asc", limit=60)
        groups = self.env["res.group.functional"].search([], order="name asc", limit=40)
        return {
            "doc": self._serialize_document_card(doc),
            "partners": [{"id": p.id, "name": p.name, "email": p.email or ""} for p in partners],
            "groups": [{"id": g.id, "name": g.name} for g in groups],
        }

    # ------------------------------------------------------------------
    # Workspace Serialization & Filtering
    # ------------------------------------------------------------------

    @api.model
    def _serialize_document_card(self, rec) -> dict:
        card = super()._serialize_document_card(rec)
        card["handler"] = rec.handler or False
        card["spreadsheet_thumbnail_checksum"] = rec.spreadsheet_thumbnail_checksum or False
        card["is_shared_externally"] = bool(rec.is_shared_externally)
        card["is_multipage"] = bool(rec.is_multipage)
        csv_preview = ""
        if (
            rec.type == "binary"
            and not rec.handler
            and (rec.file_extension == "csv" or rec.mimetype == "text/csv")
            and rec.attachment_id
            and rec.attachment_id.raw
        ):
            raw_text = _extract_bytes(rec.attachment_id.raw)[:600].decode("utf-8", errors="replace")
            csv_preview = "\n".join(raw_text.splitlines()[:8])
        card["csv_preview_text"] = csv_preview
        return card

    @api.model
    def _apply_workspace_filters(
        self, domain: list, quick_filter: str | None = None, spreadsheets_only: bool = False
    ) -> list:
        updated = list(super()._apply_workspace_filters(domain, quick_filter, spreadsheets_only))
        if spreadsheets_only or quick_filter == "spreadsheets":
            updated.append(("handler", "in", list(_SHEET_HANDLERS)))
        return updated

    # ------------------------------------------------------------------
    # Multi-page Detection & XLSX/CSV Conversion
    # ------------------------------------------------------------------

    def _is_xlsx_data_multipage(self, payload_dict: dict) -> bool:
        rel_xml = payload_dict.get("xl/_rels/workbook.xml.rels")
        if isinstance(rel_xml, str) and _count_workbook_rel_sheets(rel_xml) > 1:
            return True
        ct_xml = payload_dict.get("[Content_Types].xml")
        if isinstance(ct_xml, str) and _count_content_types_sheets(ct_xml) > 1:
            return True
        return False

    def _get_is_multipage(self) -> bool:
        self.ensure_one()
        raw_bytes = _extract_bytes(self.sudo().attachment_id.raw) if self.attachment_id else b""
        if not raw_bytes:
            return False
        if self.handler in _SHEET_HANDLERS:
            try:
                parsed = json.loads(raw_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return False
            if not isinstance(parsed, dict):
                return False
            if isinstance(parsed.get("sheets"), list):
                return len(parsed["sheets"]) > 1
            if "[Content_Types].xml" in parsed:
                return self._is_xlsx_data_multipage(parsed)
            return False
        if self.mimetype in _XLSX_MIMES or self.file_extension == "xlsx":
            try:
                with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                    if "[Content_Types].xml" in zf.namelist():
                        xml_str = zf.read("[Content_Types].xml").decode("utf-8", errors="replace")
                        return _count_content_types_sheets(xml_str) > 1
            except zipfile.BadZipFile:
                return False
        return bool(self.is_multipage)

    def _unzip_xlsx(self) -> tuple[dict, object]:
        self.ensure_one()
        raw_bytes = _extract_bytes(self.sudo().attachment_id.raw) if self.attachment_id else b""
        mime = (self.mimetype or "").lower()
        is_xlsx_mime = mime in _XLSX_MIMES
        if not is_xlsx_mime and not (self.name or "").lower().endswith(".xlsx"):
            raise UserError(_("Only Excel (.xlsx) workbooks can be imported with this converter."))
        if not raw_bytes or not zipfile.is_zipfile(io.BytesIO(raw_bytes)):
            if not is_xlsx_mime:
                raise UserError(_("This file is not a valid Excel (.xlsx) workbook."))
            raise UserError(_("The selected .xlsx file appears corrupted and cannot be unpacked."))

        extracted: dict = {}
        created_images = self.env[_ATT_MODEL].sudo()
        consumed_bytes = 0
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as archive:
                infos = archive.infolist()
                if len(infos) > _MAX_XLSX_ENTRIES:
                    raise UserError(
                        _(
                            "This workbook exceeds the limit of %(limit)s archived entries.",
                            limit=_MAX_XLSX_ENTRIES,
                        )
                    )
                normalized_names = {_normalize_zip_member(info.filename) for info in infos}
                has_ct = "[Content_Types].xml" in normalized_names
                has_xl = any(name.startswith("xl/") for name in normalized_names)
                if not has_ct or not has_xl:
                    raise UserError(
                        _(
                            "The .xlsx archive is corrupted or missing required spreadsheet XML."
                        )
                    )
                for info in infos:
                    norm_path = _normalize_zip_member(info.filename)
                    allowed, is_image = _is_whitelisted_ooxml(norm_path)
                    if not allowed:
                        continue
                    remaining = _MAX_XLSX_BYTES - consumed_bytes
                    with archive.open(info, "r") as member:
                        chunk = member.read(remaining + 1)
                    if len(chunk) > remaining:
                        raise UserError(
                            _("The uncompressed .xlsx archive exceeds the 50 MB safety threshold.")
                        )
                    consumed_bytes += len(chunk)
                    if is_image:
                        guessed_mime = mimetypes.guess_type(norm_path)[0] or "image/png"
                        img_att = (
                            self.env[_ATT_MODEL]
                            .sudo()
                            .create(
                                {
                                    "name": posixpath.basename(norm_path),
                                    "type": "binary",
                                    "raw": chunk,
                                    "mimetype": guessed_mime,
                                    "res_model": _DOC_MODEL,
                                }
                            )
                        )
                        token = img_att.generate_access_token()[0]
                        created_images |= img_att
                        extracted[norm_path] = {
                            "imageSrc": f"/web/image/{img_att.id}?access_token={token}",
                            "size": _image_dimensions(chunk),
                        }
                    elif norm_path.lower().endswith(SUPPORTED_FILE_EXTENSION):
                        extracted[norm_path] = chunk.decode("utf-8", errors="replace")
        except zipfile.BadZipFile as exc:
            raise UserError(
                _("The selected .xlsx file is damaged and could not be extracted.")
            ) from exc

        return extracted, created_images

    def _clone_access_downgrading_external(self, target_doc) -> None:
        access_sudo = self.env[_ACCESS_MODEL].sudo()
        for grant in self.sudo().access_ids:
            role = grant.role
            if role == "edit":
                if grant.partner_id and (
                    not grant.partner_id.user_ids or any(u.share for u in grant.partner_id.user_ids)
                ):
                    role = "view"
                elif grant.group_id and any(u.share for u in grant.group_id.user_ids):
                    role = "view"
            access_sudo.create(
                {
                    "document_id": target_doc.id,
                    "partner_id": grant.partner_id.id or False,
                    "group_id": grant.group_id.id or False,
                    "role": role,
                    "expiration_date": grant.expiration_date or False,
                }
            )

    def _clone_xlsx_into_spreadsheet(self, archive_source: bool = False):
        self.ensure_one()
        unzipped, images = self._unzip_xlsx()
        clean_title = _TRAILING_XLSX_RE.sub("", self.name or _("Untitled spreadsheet")).strip()
        clean_title = clean_title or _("Untitled spreadsheet")
        is_multi = self._is_xlsx_data_multipage(unzipped)
        link_role = "view" if self.access_via_link == "edit" else self.access_via_link
        new_doc = self.create(
            {
                "name": clean_title,
                "type": "binary",
                "handler": "spreadsheet",
                "folder_id": self.folder_id.id or False,
                "company_id": self.company_id.id or False,
                "partner_id": self.partner_id.id or False,
                "owner_id": self.env.uid if not self.env.user.share else False,
                "res_model": self.res_model or False,
                "res_id": self.res_id or 0,
                "access_internal": self.access_internal,
                "access_via_link": link_role,
                "is_access_via_link_hidden": self.is_access_via_link_hidden,
                "tag_ids": [Command.set(self.tag_ids.ids)],
                "spreadsheet_data": json.dumps(unzipped),
                "is_multipage": is_multi,
            }
        )
        if images:
            images.sudo().write({"res_model": _DOC_MODEL, "res_id": new_doc.id})
            new_doc.sudo().write({"spreadsheet_image_ids": [Command.set(images.ids)]})
        self._clone_access_downgrading_external(new_doc)
        if archive_source and self.active:
            self.action_archive()
        return new_doc

    def _read_csv(self, separator: str | None = None) -> list[list[str]]:
        self.ensure_one()
        raw_bytes = _extract_bytes(self.sudo().attachment_id.raw) if self.attachment_id else b""
        if not raw_bytes:
            return []
        importer = self.env["base_import.import"].create(
            {
                "res_model": _DOC_MODEL,
                "file": BinaryBytes(raw_bytes),
                "file_name": self.name or "import.csv",
                "file_type": "text/csv",
            }
        )
        options = {"encoding": "utf-8", "quoting": '"', "separator": separator or ""}
        parsed = importer._read_csv(options)
        if not parsed:
            return []
        return list(parsed[1]) if len(parsed) >= 2 else []

    def _convert_csv_to_spreadsheet_data(self, rows: list[list[str]]) -> dict:
        workbook = self._empty_spreadsheet_data()
        sheet = workbook["sheets"][0]
        sheet.setdefault("id", DEFAULT_SHEET_ID)
        cells: dict[str, str] = {}
        max_cols = 26
        for row_idx, row in enumerate(rows):
            if len(row) > max_cols:
                max_cols = len(row)
            for col_idx, cell_val in enumerate(row):
                if cell_val is None or cell_val == "":
                    continue
                xc = f"{_col_index_to_letters(col_idx)}{row_idx + 1}"
                cells[xc] = str(cell_val)
        sheet["cells"] = cells
        sheet["colNumber"] = max(sheet.get("colNumber", 26), max_cols)
        sheet["rowNumber"] = max(sheet.get("rowNumber", 100), len(rows) + 20)
        return workbook

    def _clone_csv_into_spreadsheet(
        self, separator: str | None = None, archive_source: bool = False
    ):
        self.ensure_one()
        rows = self._read_csv(separator=separator)
        workbook = self._convert_csv_to_spreadsheet_data(rows)
        clean_title = _TRAILING_CSV_RE.sub("", self.name or _("Untitled spreadsheet")).strip()
        clean_title = clean_title or _("Untitled spreadsheet")
        link_role = "view" if self.access_via_link == "edit" else self.access_via_link
        new_doc = self.create(
            {
                "name": clean_title,
                "type": "binary",
                "handler": "spreadsheet",
                "folder_id": self.folder_id.id or False,
                "company_id": self.company_id.id or False,
                "partner_id": self.partner_id.id or False,
                "owner_id": self.env.uid if not self.env.user.share else False,
                "res_model": self.res_model or False,
                "res_id": self.res_id or 0,
                "access_internal": self.access_internal,
                "access_via_link": link_role,
                "is_access_via_link_hidden": self.is_access_via_link_hidden,
                "tag_ids": [Command.set(self.tag_ids.ids)],
                "spreadsheet_data": json.dumps(workbook),
            }
        )
        self._clone_access_downgrading_external(new_doc)
        if archive_source and self.active:
            self.action_archive()
        return new_doc

    def _import_to_spreadsheet(
        self, csv_separator: str | None = None, archive_source: bool = False
    ):
        self.ensure_one()
        if (self.mimetype or "").lower() == "text/csv" or (self.name or "").lower().endswith(
            ".csv"
        ):
            return self._clone_csv_into_spreadsheet(
                separator=csv_separator, archive_source=archive_source
            )
        return self._clone_xlsx_into_spreadsheet(archive_source=archive_source)

    @api.model
    def create_xlsx_attachment_from_spreadsheet(
        self,
        exports: list[dict],
        res_model: str | bool = False,
        res_id: int = 0,
        unlink_attachment_ids: list[int] | None = None,
    ) -> list[dict]:
        """Zip client-exported spreadsheet payloads into .xlsx attachments and drop temp copies."""
        att_env = self.env[_ATT_MODEL]
        mixin = self.env["spreadsheet.mixin"]
        media_items: list[dict] = []
        for entry in exports or []:
            base_name = (entry.get("name") or _("Spreadsheet")).strip()
            file_name = base_name if base_name.lower().endswith(".xlsx") else f"{base_name}.xlsx"
            archive_bytes = mixin._zip_xslx_files(entry.get("files") or [])
            vals = {
                "name": file_name,
                "type": "binary",
                "raw": archive_bytes,
                "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
            if res_model and res_id:
                vals["res_model"] = res_model
                vals["res_id"] = int(res_id)
            created = att_env.create(vals)
            token = created.generate_access_token()[0]
            media_items.append(
                {
                    "id": created.id,
                    "name": created.name,
                    "mimetype": created.mimetype,
                    "file_size": created.file_size,
                    "access_token": token,
                    "url": f"/web/content/{created.id}?access_token={token}&download=true",
                }
            )
        if unlink_attachment_ids:
            stale = (
                att_env.browse([int(aid) for aid in unlink_attachment_ids if aid])
                .exists()
                .filtered(lambda a: a.mimetype == _OSHEET_MIME)
            )
            if stale:
                linked_doc_atts = set(
                    self.sudo()
                    .with_context(active_test=False)
                    .search([("attachment_id", "in", stale.ids)])
                    .mapped("attachment_id")
                    .ids
                )
                removable = stale.filtered(lambda a: a.id not in linked_doc_atts)
                if removable:
                    removable.unlink()
        return media_items
