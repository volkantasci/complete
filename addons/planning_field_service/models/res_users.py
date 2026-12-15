# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceResUsers(models.Model):
    _inherit = "res.users"

    def _field_service_resource(self):
        self.ensure_one()
        employee = self.employee_id
        if employee and employee.resource_id:
            return employee.resource_id
        return self.resource_ids[:1]

    def update_resource_live_location(self, latitude, longitude):  # rpc gps push
        self.ensure_one()
        if not self.has_group("planning.group_field_service_allow_geolocation"):
            return False
        try:
            lat = float(latitude)
            lng = float(longitude)
        except (TypeError, ValueError):
            return False
        resource = self._field_service_resource()
        if not resource:
            return False
        resource.sudo().write(
            {
                "live_latitude": lat,
                "live_longitude": lng,
                "live_location_last_update": fields.Datetime.now(),
            }
        )
        return True

    def should_erase_live_location(self):  # cleanup check
        self.ensure_one()
        resource = self._field_service_resource()
        if not resource:
            return True
        now = fields.Datetime.now()
        active = (
            self.env["planning.slot"]
            .sudo()
            .search_count(
                [
                    ("resource_ids", "in", resource.ids),
                    ("state", "in", ("2_published", "3_in_progress")),
                    ("end_datetime", ">=", now),
                ]
            )
        )
        return active == 0

    def erase_resource_live_location(self):  # clear gps
        for user in self:
            resource = user._field_service_resource()
            if resource:
                resource._erase_resource_live_location()
        return True
