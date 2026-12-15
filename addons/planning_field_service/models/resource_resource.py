# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class FieldServiceResourceResource(models.Model):
    _inherit = "resource.resource"

    live_latitude = fields.Float(string="Live Latitude", digits=(10, 7), readonly=True, copy=False)
    live_longitude = fields.Float(
        string="Live Longitude", digits=(10, 7), readonly=True, copy=False
    )
    live_location_last_update = fields.Datetime(
        string="Live Location Updated At", readonly=True, copy=False
    )

    def _get_work_location(self, company=None):  # work address
        self.ensure_one()
        company = company or self.company_id or self.env.company  # fallback company
        employee = self.employee_id
        if employee:
            if employee.work_contact_id:
                return employee.work_contact_id  # work contact
            if "work_location_id" in employee._fields and employee.work_location_id:
                return employee.work_location_id
        return company.partner_id

    def _erase_resource_live_location(self):  # clear live coords
        if self:
            self.sudo().write(
                {
                    "live_latitude": False,
                    "live_longitude": False,
                    "live_location_last_update": False,
                }
            )
        return True

    @api.model
    def _cron_remove_outdated_live_location(self):  # daily cleanup
        cutoff = fields.Datetime.now() - timedelta(hours=24)
        outdated = self.sudo().search(
            [
                ("live_location_last_update", "!=", False),
                ("live_location_last_update", "<", cutoff),
            ]
        )
        outdated._erase_resource_live_location()
        return len(outdated)
