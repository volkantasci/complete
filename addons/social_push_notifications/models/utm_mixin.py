# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models


class UtmMixin(models.AbstractModel):
    _inherit = "utm.mixin"

    @property
    def SELF_REQUIRED_UTM_REF(self):
        return super().SELF_REQUIRED_UTM_REF | {
            "social_push_notifications.utm_source_push_notification": (
                "Push Notification",
                "utm.source",
            ),
        }
