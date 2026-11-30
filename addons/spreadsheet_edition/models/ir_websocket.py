# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.exceptions import AccessError

COLLAB_CHANNEL_PREFIX = "spreadsheet_collaborative_session:"


class IrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    def _build_bus_channel_list(self, channels):
        channels = super()._build_bus_channel_list(channels)
        self._add_spreadsheet_collaborative_bus_channels(channels)
        return channels

    def _add_spreadsheet_collaborative_bus_channels(self, channels):
        for channel in list(channels):
            if not isinstance(channel, str) or not channel.startswith(COLLAB_CHANNEL_PREFIX):
                continue
            parts = channel[len(COLLAB_CHANNEL_PREFIX) :].split(":")
            if len(parts) < 2:
                continue
            model_name = parts[0]
            try:
                rec_id = int(parts[1])
            except (TypeError, ValueError):
                continue
            access_token = parts[3] if len(parts) >= 4 else (parts[2] if len(parts) == 3 else None)
            if model_name not in self.env:
                continue
            model_cls = self.env.registry.get(model_name)
            if not model_cls or not issubclass(model_cls, self.env.registry["spreadsheet.mixin"]):
                continue
            record = self.env[model_name].browse(rec_id).exists()
            if not record:
                continue
            try:
                record._check_collaborative_spreadsheet_access("read", access_token=access_token)
            except AccessError:
                continue
            channels.append(record)
