# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import requests
from odoo import api, fields, models

MAPBOX_TOKEN_PARAM = "web_enterprise.token_map_box"
MAPBOX_PROBE_URL = "https://api.mapbox.com/directions/v5/mapbox/driving/2.3522,48.8566;2.2945,48.8584"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    map_box_token = fields.Char(
        string="Token",
        config_parameter=MAPBOX_TOKEN_PARAM,
        default="",
        store=True,
        help="Optional provider token for custom map tile styles and driving route calculation.",
    )

    @api.onchange("map_box_token")
    def _onchange_map_box_token(self):
        raw = (self.map_box_token or "").strip()
        if not raw:
            return None
        icp = self.env["ir.config_parameter"].sudo()
        stored = (icp.get_str(MAPBOX_TOKEN_PARAM) or "").strip()
        if raw == stored:
            return None

        warning_msg = None
        try:
            resp = requests.head(
                MAPBOX_PROBE_URL,
                params={"access_token": raw},
                timeout=5,
            )
            if resp.status_code == 401:
                warning_msg = self.env._(
                    "The entered Mapbox token was rejected as invalid. "
                    "The field has been cleared so OpenStreetMap remains active."
                )
            elif resp.status_code == 403:
                warning_msg = self.env._(
                    "The entered Mapbox token does not permit requests from this server. "
                    "The field has been cleared."
                )
            elif resp.status_code >= 500:
                warning_msg = self.env._(
                    "The Mapbox routing endpoint is temporarily unavailable. "
                    "Please retry later."
                )
        except requests.RequestException:
            warning_msg = self.env._(
                "Could not reach the Mapbox validation endpoint within 5 seconds. "
                "The token has been cleared so OpenStreetMap remains active."
            )

        if warning_msg:
            self.map_box_token = ""
            return {
                "warning": {
                    "title": self.env._("Map Token Validation"),
                    "message": warning_msg,
                }
            }
        return None
