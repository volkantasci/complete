# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PlanningCalendarResource(models.Model):
    _name = "planning.calendar.resource"
    _description = "Personal Calendar Resource Filter"
    _order = "id asc"

    user_id = fields.Many2one(
        "res.users",
        string="User",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.user,
    )
    resource_id = fields.Many2one(
        "resource.resource",
        string="Resource",
        index="btree_not_null",
        ondelete="cascade",
    )
    active = fields.Boolean(default=True)
    resource_type = fields.Selection(related="resource_id.resource_type", readonly=True)
    checked = fields.Boolean(string="Checked", default=True)

    @api.model
    def get_calendar_filters(self, user_id, field_names=None, include_self=False):
        """Return sidebar filters, creating the missing Open Shifts and user resource
        filters once (R11). Existing checked states are preserved; no duplicates are made."""
        uid = int(user_id or self.env.uid)
        rows = self.search_fetch(
            [("user_id", "=", uid), ("active", "=", True)],
            ["resource_id", "checked"],
        )
        existing_res_ids = {row.resource_id.id for row in rows}
        if False not in existing_res_ids and not any(
            not row.resource_id for row in rows
        ):
            self.create({"user_id": uid, "resource_id": False, "checked": True})
        own_resources = (
            self.env["resource.resource"]
            .sudo()
            .search(
                [
                    ("user_id", "=", uid),
                    ("company_id", "in", self.env.companies.ids + [False]),
                    ("active", "=", True),
                ]
            )
        )
        missing = [res for res in own_resources if res.id not in existing_res_ids]
        if missing:
            self.create(
                [
                    {"user_id": uid, "resource_id": res.id, "checked": True}
                    for res in missing
                ]
            )
        fields_to_read = list(
            field_names or ["resource_id", "checked", "resource_type", "active"]
        )
        rows = self.search_read(
            [("user_id", "=", uid), ("active", "=", True)],
            fields=fields_to_read,
            order="id asc",
        )
        rows.sort(key=lambda row: (0 if not row.get("resource_id") else 1, row["id"]))
        return rows
