# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    databases_auth_oauth_provider_url = fields.Char(
        string='OAuth2 Provider URL',
        config_parameter='databases_auth.oauth_provider_url',
    )
    databases_auth_oauth_client_id = fields.Char(
        string='OAuth2 Client ID',
        config_parameter='databases_auth.oauth_client_id',
    )
