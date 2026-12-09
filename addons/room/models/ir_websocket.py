# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

ROOM_CHANNEL_PREFIX = "room_booking#"


class MeetingRoomIrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    def _build_bus_channel_list(self, channels: list) -> list:
        requested_tokens = []
        passthrough = []
        for entry in channels:
            if isinstance(entry, str) and entry.startswith(ROOM_CHANNEL_PREFIX):
                token = entry[len(ROOM_CHANNEL_PREFIX):]
                if token:
                    requested_tokens.append(token)
            else:
                passthrough.append(entry)
        resolved = super()._build_bus_channel_list(passthrough)
        if requested_tokens:
            valid_rooms = (
                self.env["room.room"]
                .sudo()
                .search([("access_token", "in", requested_tokens)])
            )
            for room in valid_rooms:
                resolved.append(f"{ROOM_CHANNEL_PREFIX}{room.access_token}")
        return resolved
