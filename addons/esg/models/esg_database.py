# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class EsgDatabase(models.Model,):
    _name = "esg.database"
    _description = "ESG Emission Factor Database"
    _order = "name, id"

    name = fields.Char(string="Database", required=True)
    url = fields.Char(string="Source URL")
    image = fields.Binary(string="Logo", attachment=True)
    last_update = fields.Date(string="Last Update")
    latest_version = fields.Date(string="Latest Version")
    color = fields.Integer(string="Color Index", compute="_compute_color")
    kanban_text = fields.Char(string="Summary", compute="_compute_kanban_text")
    can_be_downloaded = fields.Boolean(
        string="Can Be Downloaded", compute="_compute_can_be_downloaded"
    )

    @api.depends("name")
    def _compute_color(self):
        palette = [1, 2, 3, 4, 5, 6, 7, 8, 9]
        for database in self:
            database.color = palette[
                sum(ord(char) for char in (database.name or "")) % len(palette)
            ]

    @api.depends("name", "last_update", "latest_version")
    def _compute_kanban_text(self):
        for database in self:
            count = self.env["esg.emission.factor"].search_count(
                [("database_id", "=", database.id)]
            )
            updated = database.latest_version or database.last_update
            database.kanban_text = self.env._(
                "%(count)s factors - updated %(date)s",
                count=count,
                date=updated or self.env._("offline catalog"),
            )

    @api.depends("name")
    def _compute_can_be_downloaded(self,):
        # Catalogs are maintained locally; no outbound HTTP connector is shipped.
        for database in self:
            database.can_be_downloaded = not self.env.context.get("esg_catalog_download", True)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_seeded_databases(self):
        protected = self.env["ir.model.data"].sudo().search(
            [
                ("module", "=", "esg"),
                ("name", "in", ("esg_database_ademe", "esg_database_ipcc")),
                ("model", "=", "esg.database"),
                ("res_id", "in", self.ids),
            ]
        )
        if protected:
            raise UserError(self.env._("The built-in emission factor databases cannot be deleted."))
