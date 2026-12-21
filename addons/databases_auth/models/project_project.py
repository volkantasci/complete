# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import models
from odoo.addons.databases.api import OdooDatabaseApi


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _set_oauth_to_remote_db(self, users):
        self.ensure_one()
        if not self.database_hosting or not self.database_url:
            return False
        users = users.sudo()
        db_users = self.env['databases.user'].sudo().search([
            ('project_id', '=', self.id),
            ('login', 'in', users.mapped('login')),
        ])
        if not db_users:
            return False
        api = OdooDatabaseApi(self)
        updated = False
        for db_user in db_users:
            if db_user.local_user_id.databases_sso_uid:
                api.set_user_oauth(db_user)
                updated = True
        return updated

    def action_database_connect(self):
        self.ensure_one()
        icp = self.env['ir.config_parameter'].sudo()
        saas_sso = icp.get_bool('databases.saas_single_sign_on')
        provider = (icp.get_str('databases_auth.oauth_provider_url') or '').strip()
        if self.database_hosting == 'saas' and saas_sso and provider:
            action = self.env.user._get_action_retrieve_oauth(self.id)
            if action:
                return action
        return super().action_database_connect()
