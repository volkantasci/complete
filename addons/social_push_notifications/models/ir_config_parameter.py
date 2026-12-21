# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models
from odoo.addons.mail.tools import jwt

VAPID_PUBLIC_KEY = "social_push_notifications.vapid_public_key"
VAPID_PRIVATE_KEY = "social_push_notifications.vapid_private_key"


class IrConfigParameter(models.Model):
    _inherit = "ir.config_parameter"

    def _get_vapid_keys(self, regenerate=False, force=False):
        """Return the local VAPID key pair, generating it when missing.

        Generating a new pair invalidates all existing browser subscriptions
        because they were created for the previous application server key.
        """
        params = self.sudo()
        private_key = params.get_str(VAPID_PRIVATE_KEY)
        public_key = params.get_str(VAPID_PUBLIC_KEY)
        if regenerate or force or not private_key or not public_key:
            self.env["website.visitor.push.subscription"].sudo().search([]).unlink()
            private_key, public_key = jwt.generate_vapid_keys()
            params.set_str(VAPID_PRIVATE_KEY, private_key)
            params.set_str(VAPID_PUBLIC_KEY, public_key)
        return private_key, public_key
