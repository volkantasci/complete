# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, datetime

from odoo import api, fields, models
from odoo.addons.base.models.res_partner import _tzs
from odoo.addons.sale_renting.models.periodicity import resolve_zone
from odoo.http import request
from odoo.tools.misc import format_datetime

from .date_helpers import format_utc_offset_label


class WebsiteRentalTimezone(models.Model):
    _inherit = "website"

    @api.model
    def _tz_get(self):
        zone_names = {entry[0] for entry in _tzs if entry and entry[0]}
        zone_names.add("UTC")
        ordered = sorted(zone_names, key=lambda name: (0 if name.startswith("Etc/") else 1, name))
        return [(zone, f"{zone} {format_utc_offset_label(zone)}") for zone in ordered]

    tz = fields.Selection(
        selection="_tz_get",
        string="Timezone",
        required=True,
        default=lambda self: self.env.user.tz or "UTC",
        help="Timezone used for storefront rental windows, operating calendars, and date labels.",
    )

    def _get_utc_offset(self, tz_name=None):
        zone_id = tz_name or (self[:1].tz if self else "UTC") or "UTC"
        return format_utc_offset_label(zone_id)

    def _is_customer_in_the_same_timezone(self):
        self.ensure_one()
        visitor_tz = (request.cookies.get("tz") if request else None) or "UTC"
        site_offset = datetime.now(resolve_zone(self.tz or "UTC")).utcoffset()
        visitor_offset = datetime.now(resolve_zone(visitor_tz)).utcoffset()
        return site_offset == visitor_offset

    def _format_date(self, moment, dt_format="yyyy-MM-dd HH:mm:ss"):
        self.ensure_one()
        if not moment:
            return ""
        zone_name = self.tz or "UTC"
        if dt_format == "iso_seconds":
            aware = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
            return aware.astimezone(resolve_zone(zone_name)).strftime("%Y-%m-%d %H:%M:%S")
        return format_datetime(self.env, moment, tz=zone_name, dt_format=dt_format)
