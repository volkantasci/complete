# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettingsWebsiteSign(models.TransientModel):
    _inherit = "res.config.settings"

    website_sign_enabled = fields.Boolean(
        "Website Signature Requests",
        config_parameter="website_sign.enabled",
        help="Allow visitors to request a signature from the website page.",
    )
