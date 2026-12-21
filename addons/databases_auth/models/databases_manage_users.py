# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import models
from odoo.addons.databases.api import ApiError, OdooDatabaseApi


class DatabasesManageUsersWizard(models.TransientModel):
    _inherit = 'databases.manage_users.wizard'

    def _set_remote_oauth_id(self, database, user):
        if not database or not user or not user.databases_sso_uid:
            return False
        db_user = self.env['databases.user'].sudo().search([
            ('project_id', '=', database.id),
            ('login', '=', user.login),
        ], limit=1)
        if not db_user:
            return False
        return OdooDatabaseApi(database.sudo()).set_user_oauth(db_user)

    def _set_oauth_to_remote_dbs(self):
        self.ensure_one()
        users = self.user_ids.filtered(lambda user: user.databases_sso_uid)
        if not users:
            return True
        errors = []
        for database in self.database_ids.sudo():
            for user in users:
                try:
                    self._set_remote_oauth_id(database, user)
                except ApiError as exc:
                    errors.append(f'{database.display_name}: {exc}')
        if errors:
            message = '\n'.join(errors)
            self.error_message = (
                f'{self.error_message}\n{message}' if self.error_message else message
            )
        return True

    def action_invite_users(self):
        action = super().action_invite_users()
        self._set_oauth_to_remote_dbs()
        return action
