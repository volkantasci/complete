# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    enable_push_notifications = fields.Boolean(
        related="website_id.enable_push_notifications",
        readonly=False,
    )
    notification_request_title = fields.Char(
        related="website_id.notification_request_title",
        readonly=False,
    )
    notification_request_body = fields.Text(
        related="website_id.notification_request_body",
        readonly=False,
    )
    notification_request_delay = fields.Integer(
        related="website_id.notification_request_delay",
        readonly=False,
    )
    notification_request_icon = fields.Binary(
        related="website_id.notification_request_icon",
        readonly=False,
    )
