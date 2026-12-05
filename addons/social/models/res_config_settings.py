# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_social_demo = fields.Boolean(
        string="Enable Demo Mode",
        groups="base.group_system",
        config_parameter="social.demo_mode",
        help="Use built-in local sandbox social channels without connecting external accounts.",
    )
