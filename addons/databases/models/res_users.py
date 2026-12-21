# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class ResUsers(models.Model):
    _inherit = 'res.users'

    database_user_ids = fields.One2many(
        'databases.user',
        string='Databases',
        compute='_compute_database_user_ids',
        inverse='_inverse_database_user_ids',
    )

    @api.depends('login')
    def _compute_database_user_ids(self):
        DatabaseUsers = self.env['databases.user'].sudo()
        for user in self:
            if user.login:
                user.database_user_ids = DatabaseUsers.search([('login', '=', user.login)])
            else:
                user.database_user_ids = DatabaseUsers.browse()

    def _inverse_database_user_ids(self):
        DatabaseUsers = self.env['databases.user'].sudo()
        for user in self:
            current = DatabaseUsers.search([('login', '=', user.login)])
            removed = current - user.database_user_ids
            if removed:
                removed.unlink()

    def action_remove_from_all_database(self) -> dict:
        self.ensure_one()
        if self == self.env.user or self.id == self.env.uid:
            raise UserError(self.env._('You cannot revoke your own database access.'))
        database_users = self.env['databases.user'].sudo().search([('login', '=', self.login)])
        if database_users:
            database_users.unlink()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
