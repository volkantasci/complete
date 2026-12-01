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
        """Return sidebar filters, ensuring Open Shifts (and own resource on My Planning)."""
        uid = int(user_id or self.env.uid)
        open_row = self.search(
            [("user_id", "=", uid), ("resource_id", "=", False)],
            limit=1,
        )
        if not open_row:
            self.create({"user_id": uid, "resource_id": False, "checked": True})
        if include_self:
            own_res = (
                self.env["resource.resource"]
                .sudo()
                .search(
                    [
                        ("user_id", "=", uid),
                        ("company_id", "in", self.env.companies.ids + [False]),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
            )
            if own_res:
                own_row = self.search(
                    [("user_id", "=", uid), ("resource_id", "=", own_res.id)],
                    limit=1,
                )
                if not own_row:
                    self.create({"user_id": uid, "resource_id": own_res.id, "checked": True})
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
