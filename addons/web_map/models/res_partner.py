# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import defaultdict

from odoo import api, fields, models


def _is_valid_wgs84(lat, lng):
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return False
    if lat_f == 0.0 and lng_f == 0.0:
        return False
    return -90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0


class ResPartner(models.Model):
    _inherit = "res.partner"

    contact_address_complete = fields.Char(
        string="Complete Address",
        compute="_compute_complete_address",
        store=True,
    )

    @api.depends(lambda self: self._display_address_depends())
    def _compute_complete_address(self):
        for rec in self:
            rec.contact_address_complete = rec._display_address(
                without_name=True, separator=", "
            )

    @api.model
    def _address_fields(self):
        base_fields = super()._address_fields()
        for extra in ("partner_latitude", "partner_longitude"):
            if extra not in base_fields:
                base_fields.append(extra)
        return base_fields

    @api.model
    def _formatting_address_fields(self):
        return [
            fname
            for fname in super()._formatting_address_fields()
            if fname not in ("partner_latitude", "partner_longitude")
        ]

    @api.model
    def update_latitude_longitude(self, partners):
        """Persist geocoded partner coordinates in batches grouped by shared coordinates."""
        if not partners or not isinstance(partners, list):
            return True

        grouped_ids = defaultdict(list)
        for item in partners:
            if not isinstance(item, dict):
                continue
            pid = item.get("id")
            lat = item.get("partner_latitude")
            lng = item.get("partner_longitude")
            if not pid or not _is_valid_wgs84(lat, lng):
                continue
            grouped_ids[(float(lat), float(lng))].append(int(pid))

        if not grouped_ids:
            return True

        # Controlled elevation strictly for authenticated internal users
        is_internal = self.env.su or self.env.user.has_group("base.group_user")
        target_model = self.sudo() if is_internal else self

        for (lat_val, lng_val), id_list in grouped_ids.items():
            recs = target_model.browse(id_list).exists()
            if recs:
                recs.write(
                    {
                        "partner_latitude": lat_val,
                        "partner_longitude": lng_val,
                    }
                )
        return True
