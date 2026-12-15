# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math
from urllib.parse import quote

from odoo import models

EARTH_RADIUS_KM = 6371.0
ROAD_CURVATURE_FACTOR = 1.3
AVERAGE_SPEED_KMH = 60.0


def haversine_distance_km(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


class FieldServiceResPartner(models.Model):
    _inherit = "res.partner"

    def _has_valid_coordinates(self):
        self.ensure_one()
        return bool(self.partner_latitude or self.partner_longitude)

    def _ensure_geolocalized(self):  # locate partner
        for partner in self:
            if partner._has_valid_coordinates():
                continue
            if "geo_localize" in dir(partner):
                partner.geo_localize()
        return True

    def _get_travel_information_between_partners(self, other_partner):  # haversine
        self.ensure_one()
        other_partner.ensure_one()
        if not self._has_valid_coordinates() or not other_partner._has_valid_coordinates():
            return False
        distance_km = (
            haversine_distance_km(
                self.partner_latitude,
                self.partner_longitude,
                other_partner.partner_latitude,
                other_partner.partner_longitude,
            )
            * ROAD_CURVATURE_FACTOR
        )
        time_hours = distance_km / AVERAGE_SPEED_KMH
        return {
            "time": round(time_hours, 4),
            "distance": round(distance_km, 4),
            "duration": round(time_hours * 3600.0, 2),
            "distance_m": round(distance_km * 1000.0, 1),
        }

    def action_partner_navigate(self):  # open map link
        self.ensure_one()
        destination = ", ".join(
            part
            for part in (self.street, self.street2, self.zip, self.city, self.country_id.name)
            if part
        )
        return {
            "type": "ir.actions.act_url",
            "url": "https://www.openstreetmap.org/search?query={}".format(
                quote(destination or self.name or "")
            ),
            "target": "new",
        }
