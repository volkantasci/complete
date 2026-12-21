# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import Command, fields, models

from ..api import (
    ApiError as DatabaseApiError,
)
from ..api import (
    OdooDatabaseApi as DatabaseApiClient,
)

KPI_LABELS = {
    'documents': 'Documents in Inbox',
    'draft_entries': 'Draft Journal Entries',
    'tax_returns': 'Tax Returns',
    'users': 'Internal Users',
}


class DatabasesSynchronizationWizard(
    models.TransientModel,
):
    _name = (
        'databases.synchronization.wizard'
    )
    _description = 'Synchronize Client Databases'

    def _default_database_ids(self):
        if self.env.context.get('active_model') == 'project.project':
            return self.env.context.get('active_ids') or []
        return []

    database_ids = fields.Many2many('project.project',
        relation='databases_synchronization_database_rel',
        column1='wizard_id',
        column2='project_id',
        string='Databases',
        default=_default_database_ids,
    )
    created_database_ids = fields.Many2many('project.project',
        relation='databases_synchronization_created_database_rel',
        column1='wizard_id',
        column2='project_id',
        string='Synchronized Databases',
    )
    property_definition = fields.Many2one(
        'properties.base.definition',
        string='KPI Definition',
    )
    fetched_values = fields.Json(string='Fetched Values')
    new_properties = fields.Json(string='New Properties')
    summary_message = fields.Text(string='Summary')
    error_message = fields.Text(string='Errors')
    notify_user = fields.Boolean(string='Notify User', default=True)

    def _kpi_property_name(self, key):
        key = str(key)
        return key if key.startswith('kpi_') else f'kpi_{key}'

    def _kpi_property_definition(self, key, value):
        name = self._kpi_property_name(key)
        label = KPI_LABELS.get(str(key), name.replace('kpi_', '').replace('_', ' ').title())
        is_float = isinstance(value, float) and not isinstance(value, bool)
        value_type = 'float' if is_float else 'integer'
        return {'name': name, 'string': label, 'type': value_type}

    def _ensure_kpi_definition(self, definition, definitions):
        existing = {
            item.get('name'): item
            for item in (definition.sudo().properties_definition or [])
            if isinstance(item, dict)
        }
        changed = False
        new_definitions = []
        for item in definitions:
            if item.get('name') in existing:
                continue
            existing[item['name']] = item
            new_definitions.append(item)
            changed = True
        if changed:
            definition.sudo().write({
                'properties_definition': (
                    list(definition.sudo().properties_definition or []) + new_definitions
                ),
            })
        return changed

    def _write_users(self, db, users) -> bool:
        db = db.sudo()
        DatabaseUsers = self.env['databases.user'].sudo()
        existing = {
            user.login: user
            for user in DatabaseUsers.search([('project_id', '=', db.id)])
        }
        for remote_user in users or []:
            login = remote_user.get('login')
            if not login:
                continue
            values = {
                'name': remote_user.get('name') or login,
                'latest_authentication': (
                    remote_user.get('login_date')
                    or remote_user.get('latest_authentication')
                    or False
                ),
            }
            if login in existing:
                existing[login].write(values)
            else:
                values.update({'project_id': db.id, 'login': login})
                DatabaseUsers.create(values)
        return True

    def _write_kpis(self, db, kpi_summary) -> bool:
        db = db.sudo()
        kpi_summary = kpi_summary or {}
        definition = (
            db.database_kpi_base_definition_id
            or self.env['properties.base.definition'].sudo()._get_definition_for_property_field(
                'project.project',
                'database_kpi_properties',
            )
        )
        property_definitions = [
            self._kpi_property_definition(key, value)
            for key, value in kpi_summary.items()
        ]
        if property_definitions:
            self._ensure_kpi_definition(definition, property_definitions)
            self.property_definition = definition.id
        properties = dict(db.database_kpi_properties or {})
        for key, value in kpi_summary.items():
            properties[self._kpi_property_name(key)] = value
        db.database_kpi_properties = properties
        if 'documents' in kpi_summary:
            db.database_nb_documents = int(kpi_summary.get('documents') or 0)
        elif 'nb_documents' in kpi_summary:
            db.database_nb_documents = int(kpi_summary.get('nb_documents') or 0)
        if kpi_summary:
            fetched = dict(self.fetched_values or {})
            fetched[str(db.id)] = dict(kpi_summary)
            self.fetched_values = fetched
            current_new = list(self.new_properties or [])
            known = {
                item.get('name')
                for item in current_new
                if isinstance(item, dict)
            }
            for item in property_definitions:
                if item['name'] not in known:
                    current_new.append(item)
                    known.add(item['name'])
            self.new_properties = current_new
        return True

    def _do_synchronize(self) -> bool:
        self.ensure_one()
        errors = []
        synchronized = []
        for database in self.database_ids.sudo():
            if not database.database_hosting or not database.database_url:
                errors.append(
                    self.env._(
                        '%(database)s has no database URL configured.',
                        database=database.display_name,
                    )
                )
                continue
            try:
                api = DatabaseApiClient(database)
                users = api.list_internal_users()
                self._write_users(database, users)
                kpi_summary = api.get_kpi_summary()
                self._write_kpis(database, kpi_summary)
                api.get_database_uuid()
                database.write({
                    "database_last_synchro": fields.Datetime.now(),
                    "database_nb_synchro_errors": 0,
                })
                synchronized.append(database.id)
            except DatabaseApiError as exc:
                database.write({
                    'database_nb_synchro_errors': database.database_nb_synchro_errors + 1,
                })
                errors.append(f'{database.display_name}: {exc}')
                database.message_post(
                    body=self.env._('Database synchronization failed: %(error)s', error=exc)
                )
        self.created_database_ids = [Command.set(synchronized)]
        if errors:
            self.error_message = '\n'.join(errors)
            self.summary_message = False
        else:
            self.error_message = False
            self.summary_message = self.env._(
                'Synchronized %(count)s database(s).',
                count=len(synchronized),
            )
        return not errors

    def action_add_metrics_to_dashboard(self) -> dict:
        self.ensure_one()
        definition = self.property_definition or self.env['properties.base.definition'].sudo(
        )._get_definition_for_property_field('project.project', 'database_kpi_properties')
        new_properties = [
            item for item in (self.new_properties or [])
            if isinstance(item, dict) and item.get('name')
        ]
        if new_properties:
            self._ensure_kpi_definition(definition, new_properties)
        fetched = self.fetched_values or {}
        Project = self.env['project.project'].sudo()
        for db_id, values in fetched.items():
            try:
                database = Project.browse(int(db_id)).exists()
            except (TypeError, ValueError):
                continue
            if not database or not isinstance(values, dict):
                continue
            properties = dict(database.database_kpi_properties or {})
            for key, value in values.items():
                properties[self._kpi_property_name(key)] = value
            database.database_kpi_properties = properties
        self.write({
            'new_properties': [],
            'fetched_values': {},
            'property_definition': definition.id,
        })
        return {'type': 'ir.actions.act_window_close'}
