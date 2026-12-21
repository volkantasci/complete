# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..api import (
    ApiError as DatabaseApiError,
)
from ..api import (
    OdooDatabaseApi as DatabaseApiClient,
)


class DatabasesManageUsersWizard(models.TransientModel):
    _name = (
        'databases.manage_users.wizard'
    )
    _description = 'Manage Users on Client Databases'

    def _default_database_ids(self):
        if self.env.context.get('active_model') == 'project.project':
            return self.env.context.get('active_ids') or []
        return []

    database_ids = fields.Many2many('project.project',
        relation='databases_manage_users_database_rel',
        column1='wizard_id',
        column2='project_id',
        string='Databases',
        default=_default_database_ids,
    )
    mode = fields.Selection(
        [('invite', 'Invite Users'), ('remove', 'Remove Users')],
        string='Mode',
        required=True,
        default=lambda self: self.env.context.get('default_mode', 'invite'),
    )
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Done')],
        string='State',
        default='draft',
    )
    user_ids = fields.Many2many(
        'res.users',
        relation='databases_manage_users_user_rel',
        column1='wizard_id',
        column2='user_id',
        string='Users',
        domain="[('share', '=', False), ('active', '=', True)]",
    )
    everywhere_user_ids = fields.Many2many(
        'res.users',
        relation='databases_manage_users_everywhere_user_rel',
        column1='wizard_id',
        column2='user_id',
        string='Users Present in Every Database',
        compute='_compute_user_sets',
    )
    removable_user_ids = fields.Many2many(
        'res.users',
        relation='databases_manage_users_removable_user_rel',
        column1='wizard_id',
        column2='user_id',
        string='Removable Users',
        compute='_compute_user_sets',
    )
    summary_message = fields.Text(string='Summary')
    error_message = fields.Text(string='Errors')

    @api.depends('database_ids', 'database_ids.database_user_ids.login')
    def _compute_user_sets(self):
        Users = self.env['res.users'].sudo()
        current_login = self.env.user.login
        for wizard in self:
            databases = wizard.database_ids.sudo()
            if not databases:
                wizard.everywhere_user_ids = Users.browse()
                wizard.removable_user_ids = Users.browse()
                continue
            login_sets = [
                set(database.database_user_ids.mapped('login'))
                for database in databases
            ]
            common = set.intersection(*login_sets) if login_sets else set()
            combined = set.union(*login_sets) if login_sets else set()
            everywhere = (
                Users.search([('login', 'in', list(common)), ('share', '=', False)])
                if common
                else Users.browse()
            )
            removable = combined - {current_login}
            wizard.everywhere_user_ids = everywhere
            wizard.removable_user_ids = (
                Users.search([('login', 'in', list(removable)), ('share', '=', False)])
                if removable
                else Users.browse()
            )

    def _reopen_action(self):
        self.ensure_one()
        name = self.env._('Invite Users') if self.mode == 'invite' else self.env._('Remove Users')
        return {
            'name': name,
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _record_error(self, database, exc):
        database = database.sudo()
        database.write({
            'database_nb_synchro_errors': database.database_nb_synchro_errors + 1,
        })
        return f'{database.display_name}: {exc}'

    def action_invite_users(self) -> dict:
        self.ensure_one()
        users = self.user_ids.filtered(lambda user: not user.share)
        errors = []
        invited = []
        DatabaseUsers = self.env['databases.user'].sudo()
        for database in self.database_ids.sudo():
            if not database.database_url:
                errors.append(
                    self.env._(
                        '%(database)s has no database URL configured.',
                        database=database.display_name,
                    )
                )
                continue
            emails = [user.email or user.login for user in users if user.email or user.login]
            if emails:
                try:
                    DatabaseApiClient(database).invite_users(emails)
                except DatabaseApiError as exc:
                    errors.append(self._record_error(database, exc))
            for user in users:
                existing = DatabaseUsers.search([
                    ('project_id', '=', database.id),
                    ('login', '=', user.login),
                ], limit=1)
                if not existing:
                    DatabaseUsers.create({
                        'project_id': database.id,
                        'name': user.name or user.login,
                        'login': user.login,
                    })
            invited.append(database.display_name)
        if errors:
            self.write({
                'state': 'draft',
                'error_message': '\n'.join(errors),
                'summary_message': False,
            })
            return self._reopen_action()
        self.write({
            'state': 'done',
            'error_message': False,
            'summary_message': self.env._(
                'Invited users to %(count)s database(s): %(names)s',
                count=len(invited),
                names=', '.join(invited),
            ),
        })
        return {'type': 'ir.actions.act_window_close'}

    def action_remove_users(self) -> dict:
        self.ensure_one()
        if self.env.user.login in self.user_ids.mapped('login'):
            raise UserError(self.env._('You cannot remove your own access to a database.'))
        logins = self.user_ids.mapped('login')
        errors = []
        removed = []
        DatabaseUsers = self.env['databases.user'].sudo()
        for database in self.database_ids.sudo():
            if not database.database_url:
                errors.append(
                    self.env._(
                        '%(database)s has no database URL configured.',
                        database=database.display_name,
                    )
                )
            elif logins:
                try:
                    DatabaseApiClient(database).remove_users(logins)
                except DatabaseApiError as exc:
                    errors.append(self._record_error(database, exc))
            if logins:
                database_users = DatabaseUsers.search([
                    ('project_id', '=', database.id),
                    ('login', 'in', logins),
                ])
                if database_users:
                    database_users.unlink()
            removed.append(database.display_name)
        if errors:
            self.write({
                'state': 'draft',
                'error_message': '\n'.join(errors),
                'summary_message': False,
            })
            return self._reopen_action()
        self.write({
            'state': 'done',
            'error_message': False,
            'summary_message': self.env._(
                'Removed users from %(count)s database(s): %(names)s',
                count=len(removed),
                names=', '.join(removed),
            ),
        })
        return {'type': 'ir.actions.act_window_close'}

    @api.model
    def _get_removable_users(self, databases):
        logins = set()
        for database in databases:
            logins.update(database.database_user_ids.mapped('login'))
        logins.discard(self.env.user.login)
        if not logins:
            return self.env['res.users'].sudo().browse()
        return self.env['res.users'].sudo().search([
            ('login', 'in', list(logins)),
            ('share', '=', False),
        ])
