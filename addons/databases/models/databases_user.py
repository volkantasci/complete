# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class DatabasesUser(
    models.Model,
):
    _name = 'databases.user'
    _description = 'Database User'
    _order = 'name, id'

    project_id = fields.Many2one(
        'project.project',
        string='Database',
        required=True,
        ondelete='cascade',
        index=True,
        domain="[('database_hosting', '!=', False)]",
    )
    name = fields.Char(string='Name', required=True, index='trigram')
    login = fields.Char(string='Login', required=True, index='trigram')
    latest_authentication = fields.Datetime(string='Latest Authentication', readonly=True)
    local_user_id = fields.Many2one('res.users',
        string='Local User', compute='_compute_local_user_id',
        search="_search_local_user_id",
    )

    @api.depends('login')
    def _compute_local_user_id(self) -> None:
        Users = self.env['res.users'].sudo()
        for record in self:
            user = Users.browse()
            if record.login:
                user = Users.search([('login', '=', record.login)], limit=1)
            record.local_user_id = user

    def _search_local_user_id(self, operator: str, value) -> list:
        users = self.env['res.users'].sudo().search([('id', operator, value)])
        logins = users.mapped('login')
        if operator in ('=', 'in'):
            return [('login', 'in', logins)] if logins else [('id', '=', 0)]
        if operator in ('!=', 'not in'):
            return [('login', 'not in', logins)] if logins else [('id', '!=', 0)]
        return [('login', operator, value)]

    def action_invite_users(self) -> dict:
        self.ensure_one()
        database_project = self.project_id
        return database_project.action_database_invite_users()

    def action_remove_users(self) -> dict:
        logins = self.mapped('login')
        if self.env.user.login in logins:
            raise UserError(self.env._('You cannot remove your own access to a database.'))
        self.unlink()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def unlink(self):
        if not self.env.context.get('database_allow_self_remove'):
            if self.env.user.login in self.mapped('login'):
                raise UserError(self.env._('You cannot remove your own access to a database.'))
        return super().unlink()
