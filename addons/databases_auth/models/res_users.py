# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from urllib.parse import urlencode, urlparse, urlunparse

from odoo import fields, models, tools


class ResUsers(models.Model):
    _inherit = 'res.users'

    databases_sso_uid = fields.Char(
        string='Databases SSO User ID',
        copy=False,
    )

    def _databases_auth_generate_signup_token(self):
        return tools.hash_sign(
            self.sudo().env,
            'databases_auth_signup',
            [self.id],
            expiration_hours=24,
        )

    def _databases_auth_check_signup_token(self, token):
        if not token:
            return False
        try:
            payload = tools.verify_hash_signed(
                self.sudo().env,
                'databases_auth_signup',
                token,
            )
        except Exception:
            return False
        return bool(payload and len(payload) == 1 and payload[0] == self.id)

    def _databases_auth_get_provider_url(self):
        return (
            self.env['ir.config_parameter'].sudo().get_str(
                'databases_auth.oauth_provider_url'
            )
            or ''
        ).strip()

    def _databases_auth_authorize_url(self):
        provider = self._databases_auth_get_provider_url()
        if not provider:
            return False
        parsed = urlparse(provider)
        path = parsed.path.rstrip('/')
        if path.endswith('/tokeninfo'):
            path = path[: -len('/tokeninfo')] + '/authorize'
        elif not (path.endswith('/authorize') or path.endswith('/auth')):
            path = f'{path}/authorize'
        return urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, parsed.query, ''))

    def _databases_auth_tokeninfo_url(self):
        explicit = (
            self.env['ir.config_parameter'].sudo().get_str(
                'databases_auth.oauth_tokeninfo_url'
            )
            or ''
        ).strip()
        if explicit:
            return explicit
        provider = self._databases_auth_get_provider_url()
        if not provider:
            return False
        parsed = urlparse(provider)
        path = parsed.path.rstrip('/')
        if path.endswith('/authorize'):
            path = path[: -len('/authorize')] + '/tokeninfo'
        elif path.endswith('/auth'):
            path = path[: -len('/auth')] + '/tokeninfo'
        elif not path.endswith('/tokeninfo'):
            path = f'{path}/tokeninfo'
        return urlunparse((parsed.scheme, parsed.netloc, path, '', '', ''))

    def _databases_auth_build_state(self, database_id):
        signup_token = self._databases_auth_generate_signup_token()
        return tools.hash_sign(
            self.sudo().env,
            'databases_auth_state',
            {'r': int(database_id), 't': signup_token},
            expiration_hours=1,
        )

    def _get_action_retrieve_oauth(self, db_id):
        provider = self._databases_auth_get_provider_url()
        if not provider:
            return False
        authorize_url = self._databases_auth_authorize_url()
        icp = self.env['ir.config_parameter'].sudo()
        base_url = (icp.get_str('web.base.url') or '').rstrip('/')
        redirect_uri = f'{base_url}/databases/auth'
        client_id = icp.get_str('databases_auth.oauth_client_id') or icp.get_str(
            'database.uuid'
        ) or ''
        params = urlencode({
            'client_id': client_id,
            'redirect_uri': redirect_uri,
            'response_type': 'token',
            'scope': 'openid email',
            'state': self._databases_auth_build_state(db_id),
        })
        separator = '&' if urlparse(authorize_url).query else '?'
        return {
            'type': 'ir.actions.act_url',
            'url': f'{authorize_url}{separator}{params}',
            'target': 'self',
        }
