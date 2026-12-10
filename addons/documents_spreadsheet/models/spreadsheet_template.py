# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
import uuid

from odoo import Command, _, api, models
from odoo import fields as of
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import (
    _decode_binary_text,
    _strip_comments_from_commands_json,
    _strip_comments_from_json_data,
)
from odoo.tools import BinaryBytes

_TPL_MODEL = "spreadsheet.template"
_DOC_MODEL = "documents.document"
_REV_MODEL = "spreadsheet.revision"
_OSHEET_MIME = "application/o-spreadsheet"


class ReusableSpreadsheetTemplate(models.Model):
    _name = _TPL_MODEL
    _description = "Spreadsheet Template"
    _inherit = ["spreadsheet.mixin"]
    _order = "sequence asc, id asc"

    name = of.Char(string="Name", required=True, translate=True)
    sequence = of.Integer(string="Sequence", default=100)
    file_name = of.Char(compute="_compute_template_file_name", string="Template Export Filename")
    group_ids = of.Many2many(
        "res.groups",
        string="Access Groups",
        default=lambda self: self._default_access_groups(),
    )

    @api.model
    def _default_access_groups(self):
        internal = self.env.ref("base.group_user", raise_if_not_found=False)
        return [Command.set(internal.ids)] if internal else []

    @api.depends("name")
    def _compute_template_file_name(self) -> None:
        for tpl in self:
            base = (tpl.name or _("template")).strip()
            tpl.file_name = f"{base}.osheet.json"

    def _get_writable_rec_name_field(self) -> str:
        return "name"

    def _get_writable_record_name_field(self) -> str:
        return "name"

    def action_edit_template(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "name": self.name or _("Spreadsheet Template"),
            "tag": "action_open_template",
            "target": "fullscreen",
            "params": {"spreadsheet_id": self.id},
        }

    def action_open_spreadsheet(self) -> dict:
        return self.action_edit_template()

    @api.model
    def action_open_new_spreadsheet(self, vals: dict | None = None) -> dict:
        defaults = {
            "name": _("Untitled template"),
            "spreadsheet_binary_data": BinaryBytes(self._empty_spreadsheet_data_bin()),
        }
        if vals:
            defaults.update(vals)
        created = self.create(defaults)
        return created.action_edit_template()

    def _clone_revisions_without_comments(self, target_doc) -> str:
        rev_env = self.env[_REV_MODEL].sudo().with_context(active_test=False)
        source_revs = rev_env.search(
            [("res_model", "=", _TPL_MODEL), ("res_id", "=", self.id)],
            order="id asc",
        )
        parent_map: dict[int, int] = {}
        latest_uuid = "START_REVISION"
        snap_text = _decode_binary_text(self.sudo().spreadsheet_snapshot)
        base_text = _decode_binary_text(self.sudo().spreadsheet_binary_data)
        seed_text = snap_text or base_text
        if seed_text:
            try:
                latest_uuid = json.loads(seed_text).get("revisionId") or "START_REVISION"
            except Exception:
                latest_uuid = "START_REVISION"
        for src in source_revs:
            cloned = rev_env.create(
                {
                    "name": src.name,
                    "active": src.active,
                    "res_model": _DOC_MODEL,
                    "res_id": target_doc.id,
                    "commands": _strip_comments_from_commands_json(src.commands),
                    "revision_uuid": src.revision_uuid,
                    "parent_revision_id": parent_map.get(src.parent_revision_id.id, False),
                    "author_id": src.author_id.id,
                    "revision_date": src.revision_date,
                }
            )
            parent_map[src.id] = cloned.id
            if src.active and src.revision_uuid:
                latest_uuid = src.revision_uuid
        return latest_uuid

    def action_create_spreadsheet(self, vals: dict | None = None) -> dict:
        self.ensure_one()
        tpl_sudo = self.sudo()
        raw_base = _decode_binary_text(tpl_sudo.spreadsheet_binary_data)
        try:
            parsed_base = json.loads(raw_base) if raw_base else self._empty_spreadsheet_data()
        except json.JSONDecodeError:
            parsed_base = self._empty_spreadsheet_data()
        clean_base = _strip_comments_from_json_data(parsed_base)

        doc_vals = {
            "name": self.name or _("Untitled spreadsheet"),
            "type": "binary",
            "handler": "spreadsheet",
            "mimetype": _OSHEET_MIME,
            "spreadsheet_data": json.dumps(clean_base),
            "thumbnail": tpl_sudo.thumbnail or False,
            "thumbnail_status": "present" if tpl_sudo.thumbnail else "none",
        }
        raw_snap = _decode_binary_text(tpl_sudo.spreadsheet_snapshot)
        if raw_snap:
            try:
                clean_snap = _strip_comments_from_json_data(json.loads(raw_snap))
                doc_vals["spreadsheet_snapshot"] = BinaryBytes(
                    json.dumps(clean_snap).encode("utf-8")
                )
            except json.JSONDecodeError:
                pass
        if vals:
            doc_vals.update(vals)
        if doc_vals.get("display_thumbnail") is None and tpl_sudo.display_thumbnail:
            doc_vals["display_thumbnail"] = tpl_sudo.display_thumbnail

        new_doc = (
            self.env[_DOC_MODEL].with_context(preserve_spreadsheet_revisions=True).create(doc_vals)
        )
        if tpl_sudo.spreadsheet_image_ids:
            new_doc.sudo().write(
                {"spreadsheet_image_ids": [Command.set(tpl_sudo.spreadsheet_image_ids.ids)]}
            )
        head_uuid = self._clone_revisions_without_comments(new_doc)
        new_doc._delete_comments_from_data()
        new_doc.invalidate_recordset(["current_revision_uuid"])

        user_locale = self.env["res.lang"]._get_user_spreadsheet_locale()
        locale_msg = {
            "type": "REMOTE_REVISION",
            "version": 1,
            "serverRevisionId": head_uuid,
            "nextRevisionId": str(uuid.uuid4()),
            "commands": [{"type": "UPDATE_LOCALE", "locale": user_locale}],
        }
        new_doc._dispatch_spreadsheet_message(locale_msg)
        action = new_doc.action_open_spreadsheet()
        action.setdefault("params", {})["is_new_spreadsheet"] = True
        return action

    @api.readonly
    @api.model
    def get_spreadsheets(self, domain: list | None = None, offset: int = 0, limit: int = 9) -> dict:
        import base64

        filt = list(domain or [])
        total = self.search_count(filt)
        rows = self.search(filt, offset=offset, limit=limit, order="sequence asc, id asc")
        cards = []
        for tpl in rows:
            raw_thumb = tpl.display_thumbnail or tpl.thumbnail
            if hasattr(raw_thumb, "content"):
                encoded = base64.b64encode(raw_thumb.content).decode("ascii")
            elif isinstance(raw_thumb, (bytes, bytearray)):
                encoded = raw_thumb.decode("ascii")
            else:
                encoded = raw_thumb or False
            cards.append(
                {
                    "id": tpl.id,
                    "display_name": tpl.display_name,
                    "display_thumbnail": encoded,
                }
            )
        return {"total": total, "records": cards}
