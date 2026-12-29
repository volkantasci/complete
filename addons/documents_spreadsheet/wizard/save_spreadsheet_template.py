# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import _, models
from odoo import fields as of
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import (
    _decode_binary_text,
    _strip_comments_from_json_data,
)
from odoo.tools import BinaryBytes, clean_context

_WIZ_MODEL = "save.spreadsheet.template"
_TPL_MODEL = "spreadsheet.template"


class SaveWorkbookAsTemplateWizard(models.TransientModel):
    _name = _WIZ_MODEL
    _description = "Save Spreadsheet as Template"
    _inherit = ["spreadsheet.mixin"]

    template_name = of.Char(string="Template Name", required=True)

    def save_template(self) -> dict:
        self.ensure_one()
        raw_text = self.spreadsheet_data or _decode_binary_text(self.spreadsheet_binary_data)
        if raw_text:
            try:
                parsed = json.loads(raw_text)
                cleaned = json.dumps(_strip_comments_from_json_data(parsed)).encode("utf-8")
            except json.JSONDecodeError:
                cleaned = raw_text.encode("utf-8")
        else:
            cleaned = self._empty_spreadsheet_data_bin()
        vals = {
            "name": (self.template_name or "").strip() or _("Untitled template"),
            "spreadsheet_binary_data": BinaryBytes(cleaned),
        }
        if self.display_thumbnail:
            vals["display_thumbnail"] = self.display_thumbnail
        # Save the template with a cleaned context so no transient/action context
        # values leak into the created template record.
        env = self.env(context=clean_context(self.env.context))
        created = env[_TPL_MODEL].create(vals)
        created._delete_comments_from_data()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Template saved"),
                "message": _(
                    "“%s” is now ready in the spreadsheet template gallery.", created.name
                ),
                "type": "info",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
