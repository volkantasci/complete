# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Remote database API extension for OAuth user identifiers."""
from __future__ import annotations

from odoo.addons.databases.api import ApiError, OdooDatabaseApi


def _set_user_oauth(self, db_user):
    """Mirror the local SSO identifier onto the matching remote user."""
    local_user = db_user.sudo().local_user_id
    oauth_uid = local_user.databases_sso_uid if local_user else False
    if not oauth_uid or not db_user.login:
        return False
    domain = [('login', '=', db_user.login), ('share', '=', False)]
    user_ids = self._call(
        'res.users',
        'search',
        args=[domain],
        kwargs={'domain': domain},
    )
    if not user_ids:
        return False
    vals = {'oauth_uid': oauth_uid}
    self._call(
        'res.users',
        'write',
        args=[user_ids, vals],
        kwargs={'ids': user_ids, 'vals': vals},
    )
    return True


if not hasattr(OdooDatabaseApi, 'set_user_oauth'):
    OdooDatabaseApi.set_user_oauth = _set_user_oauth


__all__ = ['ApiError', 'OdooDatabaseApi']
