# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class SocialMediaPushExtension(models.Model):
    _inherit = "social.media"

    media_type = fields.Selection(
        selection_add=[("push_notifications", "Push Notifications")],
        ondelete={"push_notifications": "cascade"},
    )
