# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AppointmentResource(models.Model):
    _name = "appointment.resource"
    _description = "Appointment Resource"
    _inherit = ["avatar.mixin", "resource.mixin"]
    _order = "sequence, id"

    def _default_resource_calendar_id(self):
        return (
            self.env.ref(
                "appointment.appointment_default_resource_calendar",
                raise_if_not_found=False,
            )
            or self.env.company.resource_calendar_id
        )

    name = fields.Char(
        string="Resource Name",
        related="resource_id.name",
        store=True,
        readonly=False,
        required=True,
    )
    active = fields.Boolean(
        string="Active",
        related="resource_id.active",
        store=True,
        readonly=False,
        default=True,
    )
    sequence = fields.Integer(string="Sequence", required=True, default=1)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=False,
        related="resource_id.company_id",
        store=True,
        readonly=False,
    )
    resource_calendar_id = fields.Many2one(
        "resource.calendar",
        string="Opening Hours",
        default=_default_resource_calendar_id,
        related="resource_id.calendar_id",
        store=True,
        readonly=False,
    )
    capacity = fields.Integer(string="Capacity", required=True, default=1)
    shareable = fields.Boolean(
        string="Shareable",
        default=False,
        help="Allow separate bookings to share remaining seats on this resource.",
    )
    source_resource_ids = fields.Many2many(
        "appointment.resource",
        "appointment_resource_linked_appointment_resource",
        "destination_resource_id",
        "source_resource_id",
        string="Source Linked Resources",
    )
    destination_resource_ids = fields.Many2many(
        "appointment.resource",
        "appointment_resource_linked_appointment_resource",
        "source_resource_id",
        "destination_resource_id",
        string="Destination Linked Resources",
    )
    linked_resource_ids = fields.Many2many(
        "appointment.resource",
        string="Linked Resource",
        compute="_compute_linked_resource_ids",
        inverse="_inverse_linked_resource_ids",
        domain="[('id', '!=', id)]",
        help="Resources that may be combined with this one to accommodate larger groups.",
    )
    description = fields.Html(
        string="Description",
        translate=True,
        sanitize_attributes=False,
    )
    appointment_type_ids = fields.Many2many(
        "appointment.type",
        "appointment_type_appointment_resource_rel",
        "appointment_resource_id",
        "appointment_type_id",
        string="Available in",
        domain="[('schedule_based_on', '=', 'resources')]",
    )

    _check_capacity_positive = models.Constraint(
        "CHECK(capacity >= 1)",
        "Resource capacity must be at least 1.",
    )

    @api.depends("name", "capacity")
    def _compute_display_name(self):
        for resource in self:
            base_name = resource.name or ""
            if resource.capacity and resource.capacity > 1:
                resource.display_name = f"{base_name} (🪑 {resource.capacity})"
            else:
                resource.display_name = base_name

    @api.depends("source_resource_ids", "destination_resource_ids")
    def _compute_linked_resource_ids(self):
        for resource in self:
            resource.linked_resource_ids = (
                resource.source_resource_ids | resource.destination_resource_ids
            ) - resource

    def _inverse_linked_resource_ids(self):
        for resource in self:
            desired = resource.linked_resource_ids - resource
            current = (resource.source_resource_ids | resource.destination_resource_ids) - resource
            to_add = desired - current
            to_remove = current - desired
            if to_add:
                resource.destination_resource_ids |= to_add
            if to_remove:
                resource.destination_resource_ids -= to_remove
                resource.source_resource_ids -= to_remove

    def _prepare_resource_values(self, vals, tz):
        values = super()._prepare_resource_values(vals, tz)
        values["resource_type"] = "material"
        values["company_id"] = vals.get("company_id", False)
        if not values.get("calendar_id"):
            default_cal = self._default_resource_calendar_id()
            if default_cal:
                values["calendar_id"] = default_cal.id
        return values

    def unlink(self):
        self._unlink_related_appointment_leaves()
        return super().unlink()

    def _unlink_related_appointment_leaves(self):
        if not self:
            return
        leaves = (
            self.env["appointment.leave"]
            .sudo()
            .search(
                [
                    ("leave_type", "=", "resources"),
                    ("resource_ids", "in", self.ids),
                ]
            )
        )
        remaining_ids = set(self.ids)
        leaves_to_remove = leaves.filtered(
            lambda lv: lv.resource_ids and set(lv.resource_ids.ids).issubset(remaining_ids)
        )
        if leaves_to_remove:
            leaves_to_remove.unlink()

    def _get_best_combination_per_capacity(self, capacity_needed):
        """Return a dict ``{total_capacity: appointment.resource recordset}`` using DP.

        Candidate sets respect symmetric non-transitive ``linked_resource_ids``:
        a resource may stand alone or be combined with resources directly linked to it.
        Preference order for a given total capacity: fewest resources, then lowest sequence.
        """
        ordered = self.sorted(key=lambda r: (r.sequence, r.id))
        available_ids = set(ordered.ids)
        rank_by_id = {rec.id: idx for idx, rec in enumerate(ordered)}
        best_by_cap = {}

        def _consider(combo_ids, total_cap):
            key_tuple = (len(combo_ids), tuple(rank_by_id[rid] for rid in combo_ids))
            existing = best_by_cap.get(total_cap)
            if existing is None or key_tuple < existing[0]:
                best_by_cap[total_cap] = (key_tuple, combo_ids)

        for anchor in ordered:
            anchor_cap = anchor.capacity
            _consider((anchor.id,), anchor_cap)
            if anchor_cap >= capacity_needed:
                continue
            neighbors = (anchor.linked_resource_ids & ordered).sorted(
                key=lambda r: (r.sequence, r.id)
            )
            if not neighbors:
                continue
            # DP over subsets of neighbors directly linked to anchor
            dp = {anchor_cap: ((1, (rank_by_id[anchor.id],)), (anchor.id,))}
            for nb in neighbors:
                if nb.id not in available_ids or nb.id == anchor.id:
                    continue
                nb_cap = nb.capacity
                additions = []
                for cur_cap, (_cur_key, cur_ids) in dp.items():
                    if cur_cap >= capacity_needed:
                        continue
                    new_cap = cur_cap + nb_cap
                    new_ids = tuple(sorted(cur_ids + (nb.id,), key=rank_by_id.__getitem__))
                    new_key = (len(new_ids), tuple(rank_by_id[rid] for rid in new_ids))
                    additions.append((new_cap, new_key, new_ids))
                for new_cap, new_key, new_ids in additions:
                    prev = dp.get(new_cap)
                    if prev is None or new_key < prev[0]:
                        dp[new_cap] = (new_key, new_ids)
                    _consider(new_ids, new_cap)

        return {
            cap: self.browse(list(combo_ids))
            for cap, (_key, combo_ids) in sorted(best_by_cap.items())
        }
