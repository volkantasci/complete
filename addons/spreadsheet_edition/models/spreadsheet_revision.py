# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class SpreadsheetRevision(models.Model):
    _name = "spreadsheet.revision"
    _description = "Collaborative Spreadsheet Revision"
    _order = "id asc"

    name = fields.Char(string="Revision Name")
    active = fields.Boolean(default=True)
    res_model = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field="res_model",
        required=True,
        readonly=True,
    )
    commands = fields.Char(string="Commands", required=True)
    revision_uuid = fields.Char(string="Revision UUID", required=True, index=True)
    parent_revision_id = fields.Many2one(
        "spreadsheet.revision",
        string="Parent Revision",
        copy=False,
        ondelete="set null",
    )
    author_id = fields.Many2one(
        "res.users",
        string="Author",
        required=True,
        default=lambda self: self.env.user,
    )
    revision_date = fields.Datetime(
        string="Revision Date",
        required=True,
        default=fields.Datetime.now,
    )

    _initial_unique = models.UniqueIndex(
        "(res_model, res_id) WHERE parent_revision_id IS NULL"
    )
    _parent_unique = models.UniqueIndex(
        "(parent_revision_id, res_model, res_id) WHERE parent_revision_id IS NOT NULL"
    )
    _res_model_res_id_idx = models.Index("(res_model, res_id)")

    @api.depends("name", "revision_uuid")
    def _compute_display_name(self):
        for rev in self:
            rev.display_name = rev.name or rev.revision_uuid or ""

    @api.autovacuum
    def _gc_revisions(self, inactivity_days=365):
        """Promote snapshots and prune archived revisions for long-inactive workbooks."""
        icp = self.env["ir.config_parameter"].sudo()
        raw_days = icp.get_str("spreadsheet_edition.gc_revisions_inactivity_in_days")
        if raw_days:
            try:
                inactivity_days = int(raw_days)
            except ValueError:
                pass
        cutoff = fields.Datetime.now() - timedelta(days=inactivity_days)
        self.env.cr.execute(
            """
            SELECT res_model, res_id
            FROM spreadsheet_revision
            GROUP BY res_model, res_id
            HAVING MAX(write_date) < %s
            """,
            (cutoff,),
        )
        stale_pairs = self.env.cr.fetchall()
        for model_name, rec_id in stale_pairs:
            if model_name not in self.env:
                continue
            target = self.env[model_name].sudo().browse(rec_id).exists()
            if not target or not getattr(target, "spreadsheet_snapshot", False):
                continue
            target.with_context(preserve_spreadsheet_revisions=True).write(
                {"spreadsheet_binary_data": target.spreadsheet_snapshot}
            )
            archived = self.sudo().search(
                [
                    ("res_model", "=", model_name),
                    ("res_id", "=", rec_id),
                    ("active", "=", False),
                ]
            )
            if archived:
                archived.unlink()
