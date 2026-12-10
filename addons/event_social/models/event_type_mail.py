# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

from .event_mail import (
    SOCIAL_CHANNEL_KEY,
    SOCIAL_CHANNEL_LABEL,
    SOCIAL_TEMPLATE_MODEL,
    _assert_broadcast_trigger,
    _references_social_template,
)


class EventTypeMailSocialBridge(models.Model):
    _inherit = "event.type.mail"

    notification_type = fields.Selection(
        selection_add=[(SOCIAL_CHANNEL_KEY, SOCIAL_CHANNEL_LABEL)],
    )
    template_ref = fields.Reference(
        selection_add=[(SOCIAL_TEMPLATE_MODEL, SOCIAL_CHANNEL_LABEL)],
        ondelete={SOCIAL_TEMPLATE_MODEL: "cascade"},
    )

    @api.constrains("template_ref", "interval_type")
    def _check_interval_type(self):
        _assert_broadcast_trigger(self, self.env)

    @api.depends("template_ref")
    def _compute_notification_type(self):
        super()._compute_notification_type()
        for row in self:
            if _references_social_template(row):
                row.notification_type = SOCIAL_CHANNEL_KEY
