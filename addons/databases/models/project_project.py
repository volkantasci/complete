# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging

import requests
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DATABASE_HOSTING_SELECTION = [
    ('saas', 'Hosted SaaS'),
    ('paas', 'Managed PaaS'),
    ('premise', 'On Premise'),
    ('other', 'External'),
]


class ProjectProject(models.Model):
    _inherit = 'project.project'

    database_hosting = fields.Selection(DATABASE_HOSTING_SELECTION,
        string='Hosting',
        copy=False,
    )
    database_name = fields.Char(string='Database Name')
    database_url = fields.Char(string='Database URL')
    database_version = fields.Char(string='Database Version')
    database_api_login = fields.Char(
        string='Database API Login',
        groups='databases.group_databases_user',
    )
    database_api_key = fields.Char('Database API Key', store=False,
        compute='_compute_database_api_key', inverse='_inverse_database_api_key',
        groups='databases.group_databases_manager', copy=False,
    )
    database_fetch_documents = fields.Boolean(string='Fetch Documents', default=True)
    database_fetch_draft_entries = fields.Boolean(string='Draft Journal Entries', default=True)
    database_fetch_tax_returns = fields.Boolean(string='Tax Returns', default=True)
    database_kpi_base_definition_id = fields.Many2one('properties.base.definition',
        string='KPI Definition',
        compute='_compute_database_kpi_base_definition_id', compute_sudo=True,
    )
    database_kpi_properties = fields.Properties(
        string='KPIs',
        definition='database_kpi_base_definition_id.properties_definition',
        copy=True,
    )
    database_user_ids = fields.One2many(
        'databases.user',
        'project_id',
        string='Database Users',
    )
    database_last_synchro = fields.Datetime(string='Last Synchronization')
    database_nb_synchro_errors = fields.Integer(
        string='Synchronization Errors',
        default=0,
        copy=False,
    )
    database_nb_documents = fields.Integer(string='Inbox', default=0, copy=False)
    database_nb_users = fields.Integer(
        string='Users',
        compute='_compute_database_nb_users',
        store=True,
    )
    database_can_access = fields.Boolean(
        compute='_compute_database_can_access',
        search='_search_database_can_access',
    )
    user_is_database_user = fields.Boolean(
        string='Is Database User',
        compute='_compute_user_is_database_user',
        search='_search_user_is_database_user',
    )

    _database_url_unique = models.UniqueIndex(
        '(database_url)',
        'A database URL must be unique across database projects.',
    )
    _database_hosting_requires_url_sql = (
        "CHECK(COALESCE(database_hosting, '') = '' "
        "OR COALESCE(database_url, '') <> '')"
    )
    _database_url_required = models.Constraint(_database_hosting_requires_url_sql,
        'A database URL is required when a hosting type is set.',
    )

    def init(self):
        super().init()
        if self._table == 'project_project':
            self.env.cr.execute(
                'ALTER TABLE project_project ADD COLUMN IF NOT EXISTS database_api_key varchar'
            )

    @api.model
    def _normalize_user_url(self, url) -> str | bool:
        url = (url or '').strip()
        if not url:
            return False
        if '://' not in url:
            url = f'https://{url}'
        return url

    def _compute_database_api_key(self) -> None:
        ids = tuple(self.ids)
        if not ids:
            for record in self:
                record.database_api_key = False
            return
        self.env.cr.execute(
            'SELECT id, database_api_key FROM project_project WHERE id IN %s',
            (ids,),
        )
        values = dict(self.env.cr.fetchall())
        mask = '*' * 40
        for record in self:
            record.database_api_key = mask if values.get(record.id) else False

    def _inverse_database_api_key(self) -> None:
        mask = '*' * 40
        for record in self:
            value = record.database_api_key
            if value == mask:
                continue
            self.env.cr.execute(
                'UPDATE project_project SET database_api_key = %s WHERE id = %s',
                (value or None, record.id),
            )
        self.invalidate_recordset(["database_api_key"])

    def _get_api_key_value(self):
        self.ensure_one()
        self.env.cr.execute(
            'SELECT database_api_key FROM project_project WHERE id = %s',
            (self.id,),
        )
        row = self.env.cr.fetchone()
        return row[0] if row else False

    @api.depends("database_user_ids")
    def _compute_database_nb_users(self) -> None:
        for record in self:
            record.database_nb_users = len(record.database_user_ids)

    @api.depends_context('uid')
    def _compute_database_can_access(self) -> None:
        is_manager = self.env.user.has_group('databases.group_databases_manager')
        login = self.env.user.login
        for record in self:
            record.database_can_access = bool(
                record.database_hosting
                and (is_manager or login in record.database_user_ids.mapped('login'))
            )

    def _search_database_can_access(self, operator, value):
        if operator not in ('=', '!='):
            return [('id', '=', 0)]
        want = bool(value)
        if operator == '!=':
            want = not want
        is_manager = self.env.user.has_group('databases.group_databases_manager')
        if want:
            if is_manager:
                return [('id', '!=', 0)]
            return [
                ("database_hosting", "!=", False),
                ('database_user_ids.login', '=', self.env.user.login),
            ]
        if is_manager:
            return [('id', '=', 0)]
        return [
            '|',
            ('database_hosting', '=', False),
            ('database_user_ids.login', '!=', self.env.user.login),
        ]

    @api.depends_context('uid')
    def _compute_user_is_database_user(self) -> None:
        is_database_user = self.env.user.has_group('databases.group_databases_user')
        for record in self:
            record.user_is_database_user = is_database_user

    def _search_user_is_database_user(self, operator: str, value) -> list:
        is_database_user = self.env.user.has_group('databases.group_databases_user')
        if operator == '=':
            matches = is_database_user == bool(value)
        elif operator == '!=':
            matches = is_database_user != bool(value)
        elif operator in ('in', 'not in'):
            values = value if isinstance(value, (list, tuple, set)) else [value]
            matches = is_database_user in [bool(item) for item in values]
            if operator == 'not in':
                matches = not matches
        else:
            return [('id', '=', 0)]
        return [('id', '!=', 0)] if matches else [('id', '=', 0)]

    def _compute_database_kpi_base_definition_id(self) -> None:
        definition = self.env['properties.base.definition'].sudo(
        )._get_definition_for_property_field(
            'project.project',
            'database_kpi_properties',
        )
        for record in self:
            record.database_kpi_base_definition_id = definition

    @api.model_create_multi
    def create(self, vals_list):
        definition = self.env['properties.base.definition'].sudo(
        )._get_definition_for_property_field(
            'project.project',
            'database_kpi_properties',
        )
        for vals in vals_list:
            if vals.get('database_url'):
                vals['database_url'] = self._normalize_user_url(vals['database_url'])
            elif 'database_url' in vals and not vals['database_url']:
                vals['database_url'] = False
            vals.setdefault('database_kpi_base_definition_id', definition.id)
        return super().create(vals_list)

    def write(self, vals):
        if 'database_url' in vals:
            vals = dict(vals)
            vals['database_url'] = self._normalize_user_url(vals.get('database_url'))
        return super().write(vals)

    def unlink(self):
        return super(ProjectProject, self.with_context(database_allow_self_remove=True)).unlink()

    def action_open_self(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.display_name,
            'res_model': 'project.project',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _open_synchronization_wizard(self):
        projects = self.filtered(
            lambda project: project.database_hosting and not project.is_template
        )
        if not projects:
            raise UserError(self.env._('Select at least one client database to synchronize.'))
        wizard = self.env['databases.synchronization.wizard'].create({
            'database_ids': [Command.set(projects.ids)],
        })
        wizard._do_synchronize()
        return {
            'name': self.env._('Synchronization'),
            'type': 'ir.actions.act_window',
            'res_model': 'databases.synchronization.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.model
    def action_synchronize_all_databases(self) -> dict | bool:
        projects = self.search([
            ("database_hosting", "!=", False),
            ('is_template', '=', False),
        ])
        return projects._open_synchronization_wizard() if projects else False

    def action_database_synchronize(self) -> dict:
        self.ensure_one()
        if not self.database_hosting:
            raise UserError(self.env._('Only database projects can be synchronized.'))
        return self._open_synchronization_wizard()

    @api.model
    def _cron_synchronize_all_databases(self) -> bool:
        projects = self.sudo().search([
            ("database_hosting", "!=", False),
            ('is_template', '=', False),
        ])
        if not projects:
            return True
        wizard = self.env['databases.synchronization.wizard'].sudo().create({
            'database_ids': [Command.set(projects.ids)],
            'notify_user': False,
        })
        wizard._do_synchronize()
        return True

    @api.model
    def _cron_synchronize_registry(self):
        icp = self.env['ir.config_parameter'].sudo()
        url = (icp.get_str('databases.registry_url') or '').strip()
        if not url:
            return True
        api_key = (icp.get_str('databases.apikey') or '').strip()
        headers = {'Accept': 'application/json'}
        if api_key:
            headers['Authorization'] = f'bearer {api_key}'
        try:
            response = requests.get(
                f"{url.rstrip('/')}/api/databases",
                headers=headers,
                timeout=10,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            _logger.warning('Fleet registry synchronization failed: %s', exc)
            return False
        entries = payload.get('databases', payload) if isinstance(payload, dict) else payload
        if not isinstance(entries, list):
            return False
        hosting_keys = {key for key, _label in DATABASE_HOSTING_SELECTION}
        Project = self.env['project.project'].sudo()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            url_value = entry.get('url') or entry.get('database_url')
            if not url_value:
                continue
            normalized = self._normalize_user_url(url_value)
            hosting = entry.get('hosting')
            if hosting not in hosting_keys:
                hosting = 'other'
            values = {
                'name': entry.get('name') or entry.get('database_name') or url_value,
                'database_hosting': hosting,
                'database_url': normalized,
                'database_name': entry.get('database_name') or entry.get('name') or url_value,
            }
            existing = Project.search([('database_url', '=', normalized)], limit=1)
            if existing:
                existing.write(values)
            else:
                Project.create(values)
        return True

    def _get_connect_url(self):
        self.ensure_one()
        return self.database_url or False

    def action_database_connect(self) -> dict:
        self.ensure_one()
        url = self._get_connect_url()
        if not url:
            raise UserError(self.env._('No database URL is configured for this project.'))
        return {
            'type': 'ir.actions.act_url',
            'url': url,
            'target': 'new',
        }

    def action_database_invite_users(self) -> dict:
        projects = self.filtered(
            lambda project: project.database_hosting and not project.is_template
        )
        wizard = self.env['databases.manage_users.wizard'].create({
            'database_ids': [Command.set(projects.ids)],
            'mode': 'invite',
        })
        return {
            'name': self.env._('Invite Users'),
            'type': 'ir.actions.act_window',
            "res_model": "databases.manage_users.wizard",
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_database_remove_users(self, default_user_ids: list | None = None) -> dict:
        projects = self.filtered(
            lambda project: project.database_hosting and not project.is_template
        )
        wizard_vals = {
            'database_ids': [Command.set(projects.ids)],
            'mode': 'remove',
        }
        if default_user_ids:
            wizard_vals['user_ids'] = [Command.set(default_user_ids)]
        wizard = self.env['databases.manage_users.wizard'].create(wizard_vals)
        return {
            'name': self.env._('Remove Users'),
            'type': 'ir.actions.act_window',
            "res_model": "databases.manage_users.wizard",
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }
