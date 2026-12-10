# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, models
from odoo import fields as of
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import _decode_binary_text
from odoo.tools import BinaryBytes

_WIZ_MODEL = "spreadsheet.document.to.dashboard"
_DOC_MODEL = "documents.document"
_BOARD_MODEL = "spreadsheet.dashboard"
_GROUP_MODEL = "spreadsheet.dashboard.group"
_THREAD_MODEL = "spreadsheet.cell.thread"
_LIVE_HANDLER = "spreadsheet"


class PromoteDocumentToDashboardWizard(models.TransientModel):
    _name = _WIZ_MODEL
    _description = "Add Spreadsheet Document to Dashboard"

    spreadsheet_data = of.Text(string="Spreadsheet Data")
    name = of.Char(
        string="Dashboard Name",
        compute="_compute_initial_name",
        precompute=True,
        store=True,
        readonly=False,
        required=True,
    )
    document_id = of.Many2one(
        _DOC_MODEL,
        string="Source Spreadsheet",
        required=True,
        readonly=True,
        domain=lambda self: [("handler", "=", _LIVE_HANDLER)],
        ondelete="cascade",
    )
    dashboard_group_id = of.Many2one(
        _GROUP_MODEL,
        string="Dashboard Section",
        required=True,
        default=lambda self: self._default_section(),
    )
    group_ids = of.Many2many(
        "res.groups",
        string="Access Groups",
        default=lambda self: self._default_groups(),
    )

    @api.model
    def _default_section(self):
        return self.env[_GROUP_MODEL].search([], order="sequence asc, id asc", limit=1).id

    @api.model
    def _default_groups(self):
        internal = self.env.ref("base.group_user", raise_if_not_found=False)
        return [Command.set(internal.ids)] if internal else []

    @api.depends("document_id")
    def _compute_initial_name(self) -> None:
        for wiz in self:
            if wiz.document_id and not wiz.name:
                wiz.name = wiz.document_id.name

    def create_dashboard(self) -> dict:
        self.ensure_one()
        source = self.document_id
        payload_text = (
            self.spreadsheet_data
            or source.spreadsheet_data
            or _decode_binary_text(source.sudo().spreadsheet_snapshot)
            or "{}"
        )
        target_group_id = self.dashboard_group_id.id
        dashboard = self.env[_BOARD_MODEL].create(
            {
                "name": (self.name or source.name or _("Dashboard")).strip(),
                "dashboard_group_id": target_group_id,
                "group_ids": [Command.set(self.group_ids.ids)],
                "spreadsheet_binary_data": BinaryBytes(payload_text.encode("utf-8")),
            }
        )
        threads = self.env[_THREAD_MODEL].sudo().search([("document_id", "=", source.id)])
        if threads:
            threads.write({"dashboard_id": dashboard.id, "document_id": False})
        source._delete_comments_from_data()
        if source.active:
            source.action_archive()
        return {
            "type": "ir.actions.client",
            "name": dashboard.name or _("Dashboards"),
            "tag": "action_spreadsheet_dashboard",
            "target": "main",
            "params": {"dashboard_id": dashboard.id},
        }
