# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging

import requests
from odoo import http, tools
from odoo.http import request
from odoo.http.requestlib import fragment_to_query_string
from werkzeug.exceptions import Forbidden

_logger = logging.getLogger(__name__)


class DatabasesController(http.Controller):
    def _fetch_tokeninfo(self, token, user):
        url = user._databases_auth_tokeninfo_url()
        if not url:
            return None
        try:
            response = requests.get(
                url,
                params={'access_token': token},
                headers={'Authorization': f'Bearer {token}'},
                timeout=10,
            )
        except requests.RequestException as exc:
            _logger.warning('OAuth2 tokeninfo request failed: %s', exc)
            return None
        if response.status_code != 200:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    @http.route(
        '/databases/auth',
        type='http',
        auth='user',
        methods=['GET', 'POST'],
        csrf=False,
        readonly=False,
    )
    @fragment_to_query_string
    def databases_auth(self, **kwargs):
        user = request.env.user
        if not user.has_group('databases.group_databases_user'):
            raise Forbidden()
        state = kwargs.get('state')
        if not state:
            raise Forbidden()
        try:
            payload = tools.verify_hash_signed(
                request.env['ir.config_parameter'].sudo().env,
                'databases_auth_state',
                state,
            )
        except Exception:
            payload = None
        if not isinstance(payload, dict) or 'r' not in payload or 't' not in payload:
            raise Forbidden()
        try:
            database = request.env['project.project'].sudo().browse(int(payload['r'])).exists()
        except (TypeError, ValueError):
            database = None
        if not database or not database.database_hosting:
            raise Forbidden()
        if not user._databases_auth_check_signup_token(payload['t']):
            raise Forbidden()
        if not user._databases_auth_get_provider_url():
            raise Forbidden()
        token = kwargs.get('access_token') or kwargs.get('token') or kwargs.get('code')
        if not token:
            raise Forbidden()
        tokeninfo = self._fetch_tokeninfo(token, user)
        if not tokeninfo:
            raise Forbidden()
        database_uuid = request.env['ir.config_parameter'].sudo().get_str('database.uuid')
        audience = tokeninfo.get('audience')
        if isinstance(audience, (list, tuple)):
            audience_ok = bool(database_uuid) and database_uuid in audience
        else:
            audience_ok = bool(database_uuid) and audience == database_uuid
        if not audience_ok:
            raise Forbidden()
        email = (tokeninfo.get('email') or '').strip().lower()
        if not email or email != (user.email or '').strip().lower():
            raise Forbidden()
        for key in ('email_verified', 'verified_email'):
            if key in tokeninfo and not tokeninfo.get(key):
                raise Forbidden()
        sso_uid = tokeninfo.get('user_id') or tokeninfo.get('sub') or tokeninfo.get('uid')
        if not sso_uid:
            raise Forbidden()
        user.sudo().write({'databases_sso_uid': str(sso_uid)})
        try:
            database._set_oauth_to_remote_db(user)
        except Exception as exc:
            _logger.warning('Could not propagate SSO identifier to remote database: %s', exc)
        return request.redirect(database._get_connect_url(), local=False)
