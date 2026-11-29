# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import api, models


def _haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in kilometres between two WGS84 points."""
    earth_r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * earth_r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _partner_address(partner):
    parts = [
        partner.street,
        partner.street2,
        partner.zip,
        partner.city,
        partner.country_id.name if partner.country_id else "",
    ]
    return ", ".join(p for p in parts if p)


def _format_extra_value(record, fname):
    val = record[fname]
    if val is False or val is None:
        return ""
    if isinstance(val, models.BaseModel):
        return ", ".join(val.mapped("display_name"))
    return str(val)


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def complete_map_read(
        self,
        domain,
        partner_field=None,
        display_fields=None,
        order=None,
        limit=80,
        routing=False,
    ):
        """Fetch geocoded partner pins, unlocated records, bounding box, and route stats."""
        self.check_access("read")
        limit = max(1, min(int(limit or 80), 500))
        records = self.search(domain or [], limit=limit, order=order or None)

        extra_fields = [f for f in (display_fields or []) if f in self._fields]
        pins = []
        unlocated = []

        for rec in records:
            if self._name == "res.partner":
                partner = rec
            elif partner_field and partner_field in self._fields:
                partner = rec[partner_field]
            elif "partner_id" in self._fields:
                partner = rec["partner_id"]
            else:
                partner = self.env["res.partner"]

            lat = float(partner.partner_latitude or 0.0) if partner else 0.0
            lng = float(partner.partner_longitude or 0.0) if partner else 0.0
            details = [
                {
                    "name": fname,
                    "label": self._fields[fname].string,
                    "value": _format_extra_value(rec, fname),
                }
                for fname in extra_fields
                if _format_extra_value(rec, fname)
            ]
            item = {
                "id": rec.id,
                "name": rec.display_name or str(rec.id),
                "partner_id": partner.id if partner else False,
                "partner_name": partner.display_name if partner else "",
                "address": _partner_address(partner) if partner else "",
                "lat": lat,
                "lng": lng,
                "details": details,
            }
            if lat != 0.0 or lng != 0.0:
                item["index"] = len(pins) + 1
                pins.append(item)
            else:
                unlocated.append(item)

        total_distance_km = 0.0
        route_url = ""
        if routing and len(pins) >= 2:
            for prev_pin, next_pin in zip(pins, pins[1:], strict=False):
                total_distance_km += _haversine_km(
                    prev_pin["lat"], prev_pin["lng"], next_pin["lat"], next_pin["lng"]
                )
            route_param = ";".join(f"{p['lat']:.5f},{p['lng']:.5f}" for p in pins[:10])
            route_url = f"https://www.openstreetmap.org/directions?route={route_param}"

        if pins:
            lats = [p["lat"] for p in pins]
            lngs = [p["lng"] for p in pins]
            bounds = {
                "min_lat": min(lats),
                "max_lat": max(lats),
                "min_lng": min(lngs),
                "max_lng": max(lngs),
                "center_lat": (min(lats) + max(lats)) / 2.0,
                "center_lng": (min(lngs) + max(lngs)) / 2.0,
            }
        else:
            bounds = {
                "min_lat": 39.0,
                "max_lat": 41.5,
                "min_lng": 28.0,
                "max_lng": 33.5,
                "center_lat": 40.25,
                "center_lng": 30.75,
            }

        return {
            "pins": pins,
            "unlocated": unlocated,
            "bounds": bounds,
            "routing": bool(routing),
            "total_distance_km": round(total_distance_km, 2),
            "route_url": route_url,
        }
