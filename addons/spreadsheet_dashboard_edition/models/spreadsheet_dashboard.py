# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import _, api, fields, models
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import _decode_binary_text


class SpreadsheetDashboard(models.Model):
    _inherit = "spreadsheet.dashboard"

    is_from_data = fields.Boolean(
        compute="_compute_standard_data_flag",
        compute_sudo=True,
        string="Standard Dashboard",
    )

    def _compute_standard_data_flag(self):
        xml_ids = set(
            self.env["ir.model.data"]
            .sudo()
            .search([("model", "=", self._name), ("res_id", "in", self.ids)])
            .mapped("res_id")
        )
        for board in self:
            board.is_from_data = bool(board.sample_dashboard_file_path and board.id in xml_ids)

    def _get_spreadsheet_metadata(self, access_token=None):
        payload = super()._get_spreadsheet_metadata(access_token=access_token)
        payload["is_published"] = bool(self.is_published)
        payload["translation_namespace"] = self._get_dashboard_translation_namespace()
        return payload

    def action_edit_dashboard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "name": self.name,
            "target": "fullscreen",
            "tag": "action_edit_dashboard",
            "params": {"spreadsheet_id": self.id},
        }

    def action_open_spreadsheet(self):
        return self.action_edit_dashboard()

    @api.model
    def action_open_new_spreadsheet(self, vals=None):
        defaults = dict(vals or {})
        defaults.setdefault("name", _("Untitled dashboard"))
        if not defaults.get("dashboard_group_id"):
            first_section = self.env["spreadsheet.dashboard.group"].search([], limit=1)
            if first_section:
                defaults["dashboard_group_id"] = first_section.id
        return super().action_open_new_spreadsheet(vals=defaults)

    def _dashboard_is_empty(self):
        self.ensure_one()
        has_revs = self.env["spreadsheet.revision"].sudo().with_context(
            active_test=False
        ).search_count([("res_model", "=", self._name), ("res_id", "=", self.id)], limit=1)
        if has_revs:
            return False
        return super()._dashboard_is_empty()

    def _get_serialized_readonly_dashboard(self):
        self.ensure_one()
        raw_snap = _decode_binary_text(self.sudo().spreadsheet_snapshot) or _decode_binary_text(
            self.sudo().spreadsheet_binary_data
        )
        if not raw_snap:
            raw_snap = json.dumps(self._empty_spreadsheet_data())
        snapshot = json.loads(raw_snap)
        user_locale = self.env["res.lang"]._get_user_spreadsheet_locale()

        active_revs = self.env["spreadsheet.revision"].sudo().search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("active", "=", True),
            ],
            order="id asc",
        )
        revisions = []
        last_rev_id = snapshot.get("revisionId") or "START_REVISION"
        for rev in active_revs:
            try:
                cmd = json.loads(rev.commands)
                revisions.append(cmd)
                if cmd.get("nextRevisionId"):
                    last_rev_id = cmd["nextRevisionId"]
            except Exception:
                continue

        # Append transient UPDATE_LOCALE revision matching the viewing user's language (R8)
        revisions.append(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": last_rev_id,
                "nextRevisionId": f"locale-{self.env.uid}-{last_rev_id}",
                "commands": [
                    {
                        "type": "UPDATE_LOCALE",
                        "locale": user_locale,
                    }
                ],
            }
        )
        default_currency = self.env["res.currency"].get_company_currency_for_spreadsheet()
        return json.dumps(
            {
                "snapshot": snapshot,
                "revisions": revisions,
                "default_currency": default_currency,
                "translation_namespace": self._get_dashboard_translation_namespace(),
            }
        )

    @api.model
    def _get_spreadsheet_selector(self):
        if not self.env.user.has_group("spreadsheet_dashboard.group_dashboard_manager"):
            return None
        return {
            "model": self._name,
            "display_name": _("Dashboards"),
            "sequence": 10,
            "allow_create": True,
            "component": "dashboard_selector_panel",
        }
