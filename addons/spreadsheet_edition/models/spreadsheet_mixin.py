# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import json
from datetime import timedelta

import psycopg2
from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import BinaryBytes
from PIL import Image, ImageOps

COMMENT_COMMAND_TYPES = frozenset(
    {
        "ADD_COMMENT_THREAD",
        "EDIT_COMMENT_THREAD",
        "DELETE_COMMENT_THREAD",
    }
)

PUBLIC_COMMAND_PERMISSIONS = frozenset(
    {
        "UPDATE_CELL",
        "CLEAR_CELL",
        "CLEAR_CELLS",
        "UPDATE_CELL_POSITION",
        "SET_FORMATTING",
        "CLEAR_FORMATTING",
        "SET_BORDER",
        "SET_ZONE_BORDERS",
        "CREATE_SHEET",
        "DELETE_SHEET",
        "DUPLICATE_SHEET",
        "RENAME_SHEET",
        "MOVE_SHEET",
        "HIDE_SHEET",
        "SHOW_SHEET",
        "COLOR_SHEET",
        "UPDATE_SHEET_PROTECTION",
        "ADD_COLUMNS_ROWS",
        "REMOVE_COLUMNS_ROWS",
        "RESIZE_COLUMNS_ROWS",
        "HIDE_COLUMNS_ROWS",
        "UNHIDE_COLUMNS_ROWS",
        "MOVE_COLUMNS_ROWS",
        "GROUP_HEADERS",
        "UNGROUP_HEADERS",
        "FOLD_HEADER_GROUP",
        "UNFOLD_HEADER_GROUP",
        "FOLD_ALL_HEADER_GROUPS",
        "UNFOLD_ALL_HEADER_GROUPS",
        "FREEZE_COLUMNS",
        "FREEZE_ROWS",
        "UNFREEZE_COLUMNS",
        "UNFREEZE_ROWS",
        "UNFREEZE_COLUMNS_ROWS",
        "SET_GRID_LINES_VISIBILITY",
        "ADD_MERGE",
        "REMOVE_MERGE",
        "CREATE_TABLE",
        "REMOVE_TABLE",
        "UPDATE_TABLE",
        "UPDATE_TABLE_CONFIG",
        "RESIZE_TABLE",
        "CREATE_TABLE_STYLE",
        "REMOVE_TABLE_STYLE",
        "ADD_CONDITIONAL_FORMAT",
        "REMOVE_CONDITIONAL_FORMAT",
        "CHANGE_CONDITIONAL_FORMAT_PRIORITY",
        "ADD_DATA_VALIDATION_RULE",
        "REMOVE_DATA_VALIDATION_RULE",
        "ADD_NAMED_RANGE",
        "UPDATE_NAMED_RANGE",
        "DELETE_NAMED_RANGE",
        "CREATE_IMAGE",
        "UPDATE_FIGURE",
        "DELETE_FIGURE",
        "RESIZE_FIGURE",
        "UPDATE_LOCALE",
        "SORT_CELLS",
        "SPLIT_TEXT_INTO_COLUMNS",
        "REMOVE_DUPLICATES",
        "TRIM_WHITESPACE",
    }
)


def _decode_binary_text(bin_val):
    if not bin_val:
        return ""
    if hasattr(bin_val, "decode"):
        try:
            raw = bin_val.decode()
            if isinstance(raw, str) and raw.lstrip().startswith("{"):
                return raw
        except Exception:
            pass
    if hasattr(bin_val, "content"):
        try:
            return bin_val.content.decode("utf-8")
        except Exception:
            pass
    if isinstance(bin_val, (bytes, bytearray)):
        if bin_val.lstrip().startswith(b"{"):
            return bin_val.decode("utf-8")
        return base64.b64decode(bin_val).decode("utf-8")
    if isinstance(bin_val, str):
        if bin_val.lstrip().startswith("{"):
            return bin_val
        return base64.b64decode(bin_val).decode("utf-8")
    return ""


def _to_raw_image_bytes(val):
    if not val:
        return b""
    if hasattr(val, "content"):
        return val.content
    if isinstance(val, (bytes, bytearray)):
        try:
            return base64.b64decode(val, validate=True)
        except Exception:
            return bytes(val)
    if isinstance(val, str):
        payload = val.split(",", 1)[1] if "," in val and val.startswith("data:") else val
        return base64.b64decode(payload)
    return b""


def _strip_comments_from_json_data(raw_data):
    if not isinstance(raw_data, dict):
        return raw_data
    cleaned = json.loads(json.dumps(raw_data))
    cleaned.pop("comments", None)
    for sheet in cleaned.get("sheets") or []:
        if isinstance(sheet, dict):
            sheet.pop("comments", None)
    return cleaned


def _strip_comments_from_commands_json(commands_str):
    try:
        payload = json.loads(commands_str)
    except Exception:
        return commands_str
    if not isinstance(payload, dict):
        return commands_str
    cmds = payload.get("commands")
    if isinstance(cmds, list):
        filtered = [
            c for c in cmds if not (isinstance(c, dict) and c.get("type") in COMMENT_COMMAND_TYPES)
        ]
        if len(filtered) != len(cmds):
            payload["commands"] = filtered
            return json.dumps(payload)
    return commands_str


class SpreadsheetMixin(models.AbstractModel):
    _inherit = ["spreadsheet.mixin", "bus.listener.mixin"]
    _name = "spreadsheet.mixin"

    spreadsheet_snapshot = fields.Binary(string="Spreadsheet Snapshot", copy=False)
    display_thumbnail = fields.Binary(
        compute="_compute_user_thumbnail",
        inverse="_inverse_user_thumbnail",
        string="Display Thumbnail",
    )
    spreadsheet_revision_ids = fields.One2many(
        "spreadsheet.revision",
        "res_id",
        copy=False,
        domain=lambda self: [("res_model", "=", self._name)],
        groups="base.group_system",
        string="Revisions",
    )
    spreadsheet_image_ids = fields.Many2many(
        "ir.attachment",
        bypass_search_access=True,
        string="Uploaded Images",
    )
    current_revision_uuid = fields.Char(
        compute="_compute_head_revision_uuid",
        compute_sudo=True,
        string="Current Revision UUID",
    )

    def _compute_user_thumbnail(self):
        attachments = self.env["ir.attachment"].sudo()
        for workbook in self:
            if not workbook.id:
                workbook.display_thumbnail = workbook.thumbnail or False
                continue
            thumb = attachments.search(
                [
                    ("res_field", "=", "display_thumbnail"),
                    ("res_model", "=", workbook._name),
                    ("res_id", "=", workbook.id),
                    ("create_uid", "=", self.env.uid),
                ],
                limit=1,
            )
            if thumb and thumb.raw:
                workbook.display_thumbnail = (
                    BinaryBytes(thumb.raw)
                    if isinstance(thumb.raw, (bytes, bytearray))
                    else thumb.raw
                )
            else:
                workbook.display_thumbnail = workbook.thumbnail or False

    def _inverse_user_thumbnail(self):
        attachments = self.env["ir.attachment"].sudo()
        for workbook in self:
            if not workbook.id:
                continue
            prior = attachments.search(
                [
                    ("res_field", "=", "display_thumbnail"),
                    ("res_model", "=", workbook._name),
                    ("res_id", "=", workbook.id),
                    ("create_uid", "=", self.env.uid),
                ]
            )
            raw_img = _to_raw_image_bytes(workbook.display_thumbnail)
            if not raw_img:
                if prior:
                    prior.unlink()
                continue
            try:
                with Image.open(io.BytesIO(raw_img)) as opened:
                    cropped = ImageOps.fit(opened.convert("RGB"), (150, 150))
                    buf = io.BytesIO()
                    cropped.save(buf, format="JPEG", quality=85)
                    jpeg_bytes = buf.getvalue()
            except Exception:
                jpeg_bytes = raw_img
            if prior:
                prior[0].write({"raw": jpeg_bytes, "mimetype": "image/jpeg"})
            else:
                attachments.create(
                    {
                        "name": f"{workbook._name}_{workbook.id}_thumb_{self.env.uid}.jpg",
                        "res_field": "display_thumbnail",
                        "res_model": workbook._name,
                        "res_id": workbook.id,
                        "mimetype": "image/jpeg",
                        "raw": jpeg_bytes,
                    }
                )

    def _compute_head_revision_uuid(self):
        revisions = self.env["spreadsheet.revision"].sudo()
        for workbook in self:
            head = revisions.search(
                [
                    ("res_model", "=", workbook._name),
                    ("res_id", "=", workbook.id),
                    ("active", "=", True),
                ],
                order="id desc",
                limit=1,
            )
            if head:
                workbook.current_revision_uuid = head.revision_uuid
                continue
            raw_json = _decode_binary_text(workbook.spreadsheet_snapshot) or _decode_binary_text(
                workbook.spreadsheet_binary_data
            )
            rev_uuid = "START_REVISION"
            if raw_json:
                try:
                    rev_uuid = json.loads(raw_json).get("revisionId") or "START_REVISION"
                except Exception:
                    rev_uuid = "START_REVISION"
            workbook.current_revision_uuid = rev_uuid

    def _cleanup_unreferenced_images(self, attachments):
        if not attachments:
            return
        for att in attachments.sudo().exists():
            still_used = False
            for mname, mcls in self.env.registry.items():
                if not getattr(mcls, "_abstract", True) and "spreadsheet_image_ids" in mcls._fields:
                    if (
                        self.env[mname]
                        .sudo()
                        .search_count([("spreadsheet_image_ids", "in", [att.id])])
                    ):
                        still_used = True
                        break
            if not still_used:
                att.unlink()

    def write(self, vals):
        reset_history = "spreadsheet_binary_data" in vals and not self.env.context.get(
            "preserve_spreadsheet_revisions"
        )
        old_images = self.env["ir.attachment"]
        if reset_history:
            vals = dict(vals)
            vals.setdefault("spreadsheet_snapshot", False)
            old_images = self.sudo().mapped("spreadsheet_image_ids")
        res = super().write(vals)
        if reset_history:
            self.env["spreadsheet.revision"].sudo().with_context(active_test=False).search(
                [("res_model", "=", self._name), ("res_id", "in", self.ids)]
            ).unlink()
            if old_images:
                self.sudo().write({"spreadsheet_image_ids": [Command.clear()]})
                self._cleanup_unreferenced_images(old_images)
        return res

    def copy(self, default=None):
        default = dict(default or {})
        override_data = (
            "spreadsheet_binary_data" in default
            or "spreadsheet_data" in default
            or "spreadsheet_snapshot" in default
        )
        new_recs = super().copy(default=default)
        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        for src, dst in zip(self, new_recs, strict=True):
            # Link shared uploaded image attachments by reference
            if src.sudo().spreadsheet_image_ids:
                dst.sudo().write(
                    {"spreadsheet_image_ids": [Command.set(src.sudo().spreadsheet_image_ids.ids)]}
                )
            # Strip comments from copied workbook JSON
            if not override_data:
                base_text = _decode_binary_text(src.spreadsheet_binary_data)
                if base_text:
                    try:
                        cleaned = _strip_comments_from_json_data(json.loads(base_text))
                        dst.with_context(preserve_spreadsheet_revisions=True).write(
                            {"spreadsheet_binary_data": BinaryBytes(json.dumps(cleaned).encode())}
                        )
                    except Exception:
                        pass
                snap_text = _decode_binary_text(src.spreadsheet_snapshot)
                if snap_text:
                    try:
                        cleaned_snap = _strip_comments_from_json_data(json.loads(snap_text))
                        dst.with_context(preserve_spreadsheet_revisions=True).write(
                            {"spreadsheet_snapshot": BinaryBytes(json.dumps(cleaned_snap).encode())}
                        )
                    except Exception:
                        pass
                # Clone revisions preserving parent chain, stripping comment commands
                src_revs = rev_model.search(
                    [("res_model", "=", src._name), ("res_id", "=", src.id)],
                    order="id asc",
                )
                id_map = {}
                for srev in src_revs:
                    new_rev = rev_model.create(
                        {
                            "name": srev.name,
                            "active": srev.active,
                            "res_model": dst._name,
                            "res_id": dst.id,
                            "commands": _strip_comments_from_commands_json(srev.commands),
                            "revision_uuid": srev.revision_uuid,
                            "parent_revision_id": id_map.get(srev.parent_revision_id.id, False),
                            "author_id": srev.author_id.id,
                            "revision_date": srev.revision_date,
                        }
                    )
                    id_map[srev.id] = new_rev.id
        return new_recs

    def unlink(self):
        model_name = self._name
        rec_ids = list(self.ids)
        linked_images = self.sudo().mapped("spreadsheet_image_ids")
        res = super().unlink()
        if rec_ids:
            self.env["spreadsheet.revision"].sudo().with_context(active_test=False).search(
                [("res_model", "=", model_name), ("res_id", "in", rec_ids)]
            ).unlink()
            self.env["ir.attachment"].sudo().search(
                [
                    ("res_model", "=", model_name),
                    ("res_id", "in", rec_ids),
                    ("res_field", "=", "display_thumbnail"),
                ]
            ).unlink()
            self._cleanup_unreferenced_images(linked_images)
        return res

    # ------------------------------------------------------------------
    # Collaborative Access & Message Dispatch
    # ------------------------------------------------------------------

    def _is_internal_user(self):
        return not self.env.user._is_public() and self.env.user.has_group("base.group_user")

    def _check_collaborative_spreadsheet_access(self, operation, access_token=None):
        self.ensure_one()
        if access_token and hasattr(self, "_check_spreadsheet_share_access"):
            if self._check_spreadsheet_share_access(operation, access_token):
                return True
        if self._is_internal_user():
            self.check_access(operation)
            return True
        raise AccessError(_("You do not have permission to access this spreadsheet."))

    def _validate_public_commands(self, message):
        cmds = message.get("commands") or []
        for cmd in cmds:
            if not isinstance(cmd, dict):
                raise AccessError(_("External users cannot dispatch malformed commands."))
            ctype = cmd.get("type")
            if ctype not in PUBLIC_COMMAND_PERMISSIONS:
                raise AccessError(
                    _("External users are not permitted to execute command '%s'.", ctype)
                )

    def _dispatch_spreadsheet_message(self, message, access_token=None):
        self.ensure_one()
        if not isinstance(message, dict):
            return False
        msg_type = message.get("type")
        if msg_type in ("CLIENT_JOINED", "CLIENT_LEFT", "CLIENT_MOVED"):
            self._check_collaborative_spreadsheet_access("read", access_token=access_token)
            self._bus_send("spreadsheet", message)
            return True

        self._check_collaborative_spreadsheet_access("write", access_token=access_token)
        is_internal = self._is_internal_user()

        if msg_type == "SNAPSHOT":
            if not is_internal:
                raise AccessError(_("Only internal users may create spreadsheet snapshots."))
            return self._handle_snapshot_message(message)

        if msg_type in ("REMOTE_REVISION", "REVISION_UNDONE", "REVISION_REDONE"):
            if not is_internal:
                self._validate_public_commands(message)
            return self._handle_revision_message(message)

        raise AccessError(_("Unsupported collaborative message type '%s'.", msg_type))

    def _handle_revision_message(self, message):
        msg_type = message.get("type")
        server_rev_id = message.get("serverRevisionId")
        next_rev_id = message.get("nextRevisionId")
        if not next_rev_id:
            return False

        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)

        # R2: Author-only undo/redo guard
        if msg_type in ("REVISION_UNDONE", "REVISION_REDONE"):
            target_uuid = (
                message.get("undoneRevisionId")
                if msg_type == "REVISION_UNDONE"
                else message.get("redoneRevisionId")
            )
            target_rev = rev_model.search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "=", self.id),
                    ("revision_uuid", "=", target_uuid),
                ],
                limit=1,
            )
            if not target_rev or target_rev.author_id.id != self.env.user.id:
                raise AccessError(_("Only the original author may undo or redo this revision."))

        # R1: Strict revision ordering
        if server_rev_id != self.current_revision_uuid:
            return False

        parent_rev = rev_model.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("revision_uuid", "=", server_rev_id),
            ],
            order="id desc",
            limit=1,
        )
        # If there are existing revisions at all, parent_rev must exist
        if not parent_rev:
            any_rev = rev_model.search(
                [("res_model", "=", self._name), ("res_id", "=", self.id)],
                order="id desc",
                limit=1,
            )
            if any_rev:
                return False

        stored_payload = {k: v for k, v in message.items() if k not in ("clientId",)}
        try:
            with self.env.cr.savepoint():
                rev_model.create(
                    {
                        "res_model": self._name,
                        "res_id": self.id,
                        "commands": json.dumps(stored_payload),
                        "revision_uuid": next_rev_id,
                        "parent_revision_id": parent_rev.id if parent_rev else False,
                        "author_id": self.env.user.id,
                    }
                )
        except psycopg2.IntegrityError:
            return False

        self.invalidate_recordset(["current_revision_uuid"])
        self._bus_send("spreadsheet", message)
        return True

    def _handle_snapshot_message(self, message):
        server_rev_id = message.get("serverRevisionId")
        next_rev_id = message.get("nextRevisionId")
        data = message.get("data")
        if not isinstance(data, dict) or not next_rev_id:
            return False
        if data.get("revisionId") != next_rev_id:
            return False
        if server_rev_id != self.current_revision_uuid:
            return False

        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        parent_rev = rev_model.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("revision_uuid", "=", server_rev_id),
            ],
            order="id desc",
            limit=1,
        )
        active_revs = rev_model.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("active", "=", True),
            ]
        )

        marker = {
            "type": "SNAPSHOT_CREATED",
            "version": message.get("version", 1),
            "serverRevisionId": server_rev_id,
            "nextRevisionId": next_rev_id,
        }
        try:
            with self.env.cr.savepoint():
                rev_model.create(
                    {
                        "res_model": self._name,
                        "res_id": self.id,
                        "active": False,
                        "commands": json.dumps(marker),
                        "revision_uuid": next_rev_id,
                        "parent_revision_id": parent_rev.id if parent_rev else False,
                        "author_id": self.env.user.id,
                    }
                )
                if active_revs:
                    active_revs.write({"active": False})
                self.sudo().with_context(preserve_spreadsheet_revisions=True).write(
                    {"spreadsheet_snapshot": BinaryBytes(json.dumps(data).encode())}
                )
        except psycopg2.IntegrityError:
            return False

        self.invalidate_recordset(["current_revision_uuid", "spreadsheet_snapshot"])
        self._bus_send("spreadsheet", marker)
        return True

    # ------------------------------------------------------------------
    # Serialized Editor Payload & Metadata
    # ------------------------------------------------------------------

    def _get_writable_rec_name_field(self):
        rec_name = self._rec_name or "name"
        if rec_name in self._fields and not self._fields[rec_name].readonly:
            return rec_name
        return False

    def _get_writable_record_name_field(self):
        return self._get_writable_rec_name_field()

    def _delete_comments_from_data(self):
        """Remove spreadsheet comment threads from stored workbook payloads and revisions."""
        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        for workbook in self:
            updates = {}
            for bin_field in ("spreadsheet_binary_data", "spreadsheet_snapshot"):
                decoded = _decode_binary_text(workbook.sudo()[bin_field])
                if not decoded:
                    continue
                try:
                    parsed = json.loads(decoded)
                except Exception:
                    continue
                sanitized = _strip_comments_from_json_data(parsed)
                if sanitized != parsed:
                    updates[bin_field] = BinaryBytes(json.dumps(sanitized).encode("utf-8"))
            if updates:
                workbook.sudo().with_context(preserve_spreadsheet_revisions=True).write(updates)
            revisions = rev_model.search(
                [("res_model", "=", workbook._name), ("res_id", "=", workbook.id)]
            )
            for rev in revisions:
                cleaned_cmds = _strip_comments_from_commands_json(rev.commands)
                if cleaned_cmds != rev.commands:
                    rev.write({"commands": cleaned_cmds})
        return True

    def _get_spreadsheet_metadata(self, access_token=None):
        self.ensure_one()
        is_internal = self._is_internal_user()
        has_write = False
        try:
            self._check_collaborative_spreadsheet_access("write", access_token=access_token)
            has_write = True
        except AccessError:
            has_write = False

        # R3: Snapshot requested when latest active revision is older than 2 hours
        snapshot_requested = False
        if has_write and is_internal:
            latest_active = (
                self.env["spreadsheet.revision"]
                .sudo()
                .search(
                    [
                        ("res_model", "=", self._name),
                        ("res_id", "=", self.id),
                        ("active", "=", True),
                    ],
                    order="id desc",
                    limit=1,
                )
            )
            if latest_active and latest_active.create_date:
                if fields.Datetime.now() - latest_active.create_date > timedelta(hours=2):
                    snapshot_requested = True

        company = self.env.company
        company_colors = [c for c in (company.primary_color, company.secondary_color) if c]
        meta = {
            "id": self.id,
            "name": self.display_name or "",
            "snapshot_requested": snapshot_requested,
            "has_write_access": has_write,
            "default_currency": self.env["res.currency"].get_company_currency_for_spreadsheet(),
            "user_locale": self.env["res.lang"]._get_user_spreadsheet_locale(),
            "company_colors": company_colors,
        }
        if is_internal:
            meta["writable_rec_name_field"] = self._get_writable_rec_name_field()
        return meta

    def _get_serialized_spreadsheet_data_body(self, access_token=None):
        self.ensure_one()
        self._check_collaborative_spreadsheet_access("read", access_token=access_token)
        meta = self._get_spreadsheet_metadata(access_token=access_token)
        raw_data = self._get_spreadsheet_serialized_snapshot()

        active_revs = (
            self.env["spreadsheet.revision"]
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "=", self.id),
                    ("active", "=", True),
                ],
                order="id asc",
            )
        )
        rev_strings = ",".join(r.commands for r in active_revs if r.commands)
        parts = [f"{json.dumps(k)}:{json.dumps(v)}" for k, v in meta.items()]
        parts.append(f'"data":{raw_data}')
        parts.append(f'"revisions":[{rev_strings}]')
        return "{" + ",".join(parts) + "}"

    def _get_spreadsheet_serialized_snapshot(self):
        """Return the serialized snapshot JSON, falling back to an empty object (R24).

        A snapshot attachment whose file is missing from the filestore decodes to
        empty content; return ``{}`` instead of an empty string so the JSON reader
        downstream does not fail. When no snapshot exists, keep using the base
        spreadsheet data (or an empty object).
        """
        self.ensure_one()
        if self.sudo().spreadsheet_snapshot:
            return _decode_binary_text(self.sudo().spreadsheet_snapshot) or "{}"
        raw_data = _decode_binary_text(self.sudo().spreadsheet_binary_data)
        if not raw_data:
            raw_data = json.dumps(self._empty_spreadsheet_data())
        return raw_data

    # ------------------------------------------------------------------
    # Actions, Target Selector, Version History, & Filter Suggestions
    # ------------------------------------------------------------------

    def action_open_spreadsheet(self):
        self.ensure_one()
        raise NotImplementedError(_("Subclasses must implement action_open_spreadsheet."))

    @api.model
    def action_open_new_spreadsheet(self, vals=None):
        rec = self.create(vals or {})
        return rec.action_open_spreadsheet()

    @api.model
    def _get_spreadsheet_selector(self):
        """Override in concrete spreadsheet models to register a tab in Insert in Spreadsheet."""
        return None

    @api.readonly
    @api.model
    def get_selector_spreadsheet_models(self):
        results = []
        for model_name, model_cls in self.env.registry.items():
            if getattr(model_cls, "_abstract", True):
                continue
            if not issubclass(model_cls, self.env.registry["spreadsheet.mixin"]):
                continue
            model = self.env[model_name]
            if not (model.has_access("create") and model.has_access("write")):
                continue
            descriptor = model._get_spreadsheet_selector()
            if descriptor:
                results.append(descriptor)
        results.sort(key=lambda item: (item.get("sequence", 100), item.get("display_name", "")))
        return results

    @api.readonly
    @api.model
    def get_spreadsheets(self, domain=None, offset=0, limit=9):
        dom = list(domain or [])
        total = self.search_count(dom)
        records = self.search(dom, offset=offset, limit=limit, order="write_date desc, id desc")
        rows = []
        for rec in records:
            thumb = rec.display_thumbnail
            if hasattr(thumb, "content"):
                thumb_str = base64.b64encode(thumb.content).decode("ascii")
            elif isinstance(thumb, (bytes, bytearray)):
                thumb_str = thumb.decode("ascii")
            else:
                thumb_str = thumb or False
            rows.append(
                {
                    "id": rec.id,
                    "display_name": rec.display_name,
                    "display_thumbnail": thumb_str,
                }
            )
        return {
            "total": total,
            "records": rows,
        }

    def get_spreadsheet_history(self, from_snapshot=False):
        self.ensure_one()
        self.check_access("read")
        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        domain = [("res_model", "=", self._name), ("res_id", "=", self.id)]
        if from_snapshot and self.sudo().spreadsheet_snapshot:
            base_text = _decode_binary_text(self.sudo().spreadsheet_snapshot)
            domain.append(("active", "=", True))
        else:
            base_text = _decode_binary_text(self.sudo().spreadsheet_binary_data)
            if not base_text:
                base_text = json.dumps(self._empty_spreadsheet_data())
        revs = rev_model.search(domain, order="id asc")
        rev_list = []
        for rev in revs:
            try:
                cmd_obj = json.loads(rev.commands)
            except Exception:
                continue
            cmd_obj["id"] = rev.id
            cmd_obj["name"] = rev.name or ""
            cmd_obj["user"] = [rev.author_id.id, rev.author_id.name]
            cmd_obj["timestamp"] = fields.Datetime.to_string(rev.revision_date or rev.create_date)
            rev_list.append(cmd_obj)
        return {
            "name": self.display_name or "",
            "data": json.loads(base_text),
            "revisions": rev_list,
            "default_currency": self.env["res.currency"].get_company_currency_for_spreadsheet(),
            "user_locale": self.env["res.lang"]._get_user_spreadsheet_locale(),
        }

    def rename_revision(self, revision_id, name):
        self.ensure_one()
        self.check_access("write")
        rev = (
            self.env["spreadsheet.revision"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("id", "=", revision_id),
                    ("res_model", "=", self._name),
                    ("res_id", "=", self.id),
                ],
                limit=1,
            )
        )
        if not rev:
            raise UserError(_("Revision could not be found for this spreadsheet."))
        rev.write({"name": (name or "").strip()})
        return True

    def fork_history(self, revision_id, spreadsheet_snapshot, default=None):
        self.ensure_one()
        if not self._is_internal_user():
            raise AccessError(_("External users cannot duplicate version history."))
        self.check_access("read")
        self.check_access("create")
        cleaned_snap = _strip_comments_from_json_data(spreadsheet_snapshot)
        vals = dict(default or {})
        vals["spreadsheet_snapshot"] = BinaryBytes(json.dumps(cleaned_snap).encode())
        # Copy base record without copying newer revisions, then replay up to revision_id
        base_text = _decode_binary_text(self.sudo().spreadsheet_binary_data)
        if base_text:
            try:
                cleaned_base = _strip_comments_from_json_data(json.loads(base_text))
                vals["spreadsheet_binary_data"] = BinaryBytes(json.dumps(cleaned_base).encode())
            except Exception:
                pass
        new_rec = self.with_context(preserve_spreadsheet_revisions=True).copy(default=vals)
        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        src_revs = rev_model.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("id", "<=", revision_id),
            ],
            order="id asc",
        )
        id_map = {}
        for srev in src_revs:
            copied = rev_model.create(
                {
                    "name": srev.name,
                    "active": False,
                    "res_model": new_rec._name,
                    "res_id": new_rec.id,
                    "commands": _strip_comments_from_commands_json(srev.commands),
                    "revision_uuid": srev.revision_uuid,
                    "parent_revision_id": id_map.get(srev.parent_revision_id.id, False),
                    "author_id": srev.author_id.id,
                    "revision_date": srev.revision_date,
                }
            )
            id_map[srev.id] = copied.id
        return new_rec.action_open_spreadsheet()

    def restore_spreadsheet_version(self, revision_id, spreadsheet_snapshot):
        self.ensure_one()
        if not self._is_internal_user():
            raise AccessError(_("External users cannot restore spreadsheet versions."))
        self.check_access("write")
        rev_model = self.env["spreadsheet.revision"].sudo().with_context(active_test=False)
        target_rev = rev_model.search(
            [
                ("id", "=", revision_id),
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
            ],
            limit=1,
        )
        if not target_rev:
            raise UserError(_("Selected revision was not found."))
        newer = rev_model.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("id", ">", target_rev.id),
            ]
        )
        snap_data = dict(spreadsheet_snapshot or {})
        new_uuid = snap_data.get("revisionId") or f"restore-{target_rev.id}"
        snap_data["revisionId"] = new_uuid
        marker = {
            "type": "SNAPSHOT_CREATED",
            "version": 1,
            "serverRevisionId": target_rev.revision_uuid,
            "nextRevisionId": new_uuid,
        }
        try:
            with self.env.cr.savepoint():
                if newer:
                    newer.unlink()
                remaining = rev_model.search(
                    [
                        ("res_model", "=", self._name),
                        ("res_id", "=", self.id),
                        ("active", "=", True),
                    ]
                )
                if remaining:
                    remaining.write({"active": False})
                rev_model.create(
                    {
                        "res_model": self._name,
                        "res_id": self.id,
                        "active": False,
                        "commands": json.dumps(marker),
                        "revision_uuid": new_uuid,
                        "parent_revision_id": target_rev.id,
                        "author_id": self.env.user.id,
                    }
                )
                self.sudo().with_context(preserve_spreadsheet_revisions=True).write(
                    {"spreadsheet_snapshot": BinaryBytes(json.dumps(snap_data).encode())}
                )
        except psycopg2.IntegrityError as exc:
            raise UserError(
                _("A concurrent update occurred while restoring this version. Please try again.")
            ) from exc

        self.invalidate_recordset(["current_revision_uuid", "spreadsheet_snapshot"])
        self._bus_send("spreadsheet", marker)
        return self.action_open_spreadsheet()

    @api.readonly
    @api.model
    def get_search_view_archs(self, action_xml_ids=None):
        """Return search view XML arch strings keyed by model for Global Filter suggestions."""
        result = {}
        for xml_id in action_xml_ids or []:
            if not xml_id or "." not in str(xml_id):
                continue
            act = self.env.ref(xml_id, raise_if_not_found=False)
            if not act or act._name != "ir.actions.act_window" or not act.res_model:
                continue
            model_name = act.res_model
            if model_name in result or model_name not in self.env:
                continue
            model = self.env[model_name]
            if not model.has_access("read"):
                continue
            view_id = act.search_view_id.id if act.search_view_id else False
            try:
                view_info = model.get_view(view_id=view_id, view_type="search")
                if view_info and view_info.get("arch"):
                    result[model_name] = view_info["arch"]
            except Exception:
                continue
        return result
