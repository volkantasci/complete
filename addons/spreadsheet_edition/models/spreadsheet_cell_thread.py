# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from urllib.parse import urlencode

from odoo import api, fields, models


class SpreadsheetCellThread(models.Model):
    _name = "spreadsheet.cell.thread"
    _description = "Spreadsheet Cell Discussion Thread"
    _inherit = ["mail.thread"]

    display_name = fields.Char(compute="_compute_display_name", compute_sudo=True)

    @api.model
    def _get_record_fields(self):
        """Extensible tuple of Many2one field names linking to parent spreadsheet models."""
        return ()

    def _get_spreadsheet_record(self):
        self.ensure_one()
        for fname in self._get_record_fields():
            linked = getattr(self, fname, False)
            if linked:
                return linked
        return self.env["spreadsheet.mixin"]

    def _compute_display_name(self):
        for thread in self:
            parent = thread._get_spreadsheet_record()
            thread.display_name = parent.display_name if parent else ""

    @api.model_create_multi
    def create(self, vals_list):
        return super(
            SpreadsheetCellThread, self.with_context(mail_create_nolog=True)
        ).create(vals_list)

    def message_post(self, **kwargs):
        kwargs.setdefault("email_layout_xmlid", "spreadsheet_edition.mail_notification_layout")
        return super().message_post(**kwargs)

    def message_notify(self, **kwargs):
        kwargs.setdefault("email_layout_xmlid", "spreadsheet_edition.mail_notification_layout")
        return super().message_notify(**kwargs)

    @api.readonly
    def get_spreadsheet_access_action(self):
        self.ensure_one()
        parent = self.sudo()._get_spreadsheet_record()
        if parent and parent.with_env(self.env).has_access("read"):
            action = parent.with_env(self.env).action_open_spreadsheet()
            if isinstance(action, dict):
                params = dict(action.get("params") or {})
                params["thread_id"] = self.id
                action["params"] = params
                return action
        return {
            "type": "ir.actions.client",
            "tag": "home",
        }

    def _get_access_action(self, access_uid=None, force_website=False):
        self.ensure_one()
        parent = self.sudo()._get_spreadsheet_record()
        if not parent:
            return super()._get_access_action(access_uid=access_uid, force_website=force_website)
        action = parent.action_open_spreadsheet()
        tag = action.get("tag") if isinstance(action, dict) else ""
        query = urlencode(
            {
                "action": tag,
                "spreadsheet_id": parent.id,
                "thread_id": self.id,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/?{query}",
            "target": "self",
            "target_type": "public",
        }
