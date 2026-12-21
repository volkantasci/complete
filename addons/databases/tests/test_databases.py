# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from unittest.mock import patch

import requests
from odoo import Command
from odoo.addons.databases.api import (
    ApiError,
    OdooDatabaseApi,
    OdooDatabaseXmlrpcApi,
)
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDatabases(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref('base.user_admin', raise_if_not_found=False)
        cls.manager = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'Database Manager',
            'login': 'database.manager',
            'email': 'database.manager@example.com',
            'group_ids': [Command.set([cls.env.ref('databases.group_databases_manager').id])],
        })
        cls.db_user = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'Database Member',
            'login': 'database.member',
            'email': 'database.member@example.com',
            'group_ids': [Command.set([cls.env.ref('databases.group_databases_user').id])],
        })
        cls.project_user = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'Project Member',
            'login': 'project.member',
            'email': 'project.member@example.com',
            'group_ids': [Command.set([cls.env.ref('project.group_project_user').id])],
        })

    def _create_database(self, name, url, hosting='premise', **extra):
        values = {
            'name': name,
            'database_hosting': hosting,
            'database_url': url,
        }
        values.update(extra)
        return self.env['project.project'].sudo().create(values)

    def _assign_user(self, project, user):
        return self.env['databases.user'].sudo().create({
            'project_id': project.id,
            'name': user.name,
            'login': user.login,
        })

    def test_url_normalization_and_masked_api_key(self):
        project = self._create_database('Fleet One', 'erp.one.example')
        self.assertEqual(project.database_url, 'https://erp.one.example')
        project.write({'database_api_key': 'secret-key-value'})
        self.assertEqual(project.database_api_key, '*' * 40)
        project.invalidate_recordset(['database_api_key'])
        self.assertEqual(project.read(['database_api_key'])[0]['database_api_key'], '*' * 40)
        self.env.cr.execute(
            'SELECT database_api_key FROM project_project WHERE id = %s',
            (project.id,),
        )
        self.assertEqual(self.env.cr.fetchone()[0], 'secret-key-value')
        project.write({'database_api_key': '*' * 40})
        project.invalidate_recordset(['database_api_key'])
        self.env.cr.execute(
            'SELECT database_api_key FROM project_project WHERE id = %s',
            (project.id,),
        )
        self.assertEqual(self.env.cr.fetchone()[0], 'secret-key-value')
        project.write({'database_api_key': False})
        project.invalidate_recordset(['database_api_key'])
        self.assertFalse(project.database_api_key)

    def test_url_constraints(self):
        project = self._create_database('Fleet One', 'erp.one.example')
        self.assertEqual(project.database_url, 'https://erp.one.example')
        with self.assertRaises(Exception), self.env.cr.savepoint():  # noqa: B017
            self._create_database('Fleet Duplicate', 'erp.one.example')
        with self.assertRaises(Exception), self.env.cr.savepoint():  # noqa: B017
            self._create_database('Fleet Missing', False)
        self.assertTrue(project.exists())

    def test_rbac_isolation(self):
        project_one = self._create_database('Fleet One', 'erp.one.example')
        project_two = self._create_database('Fleet Two', 'erp.two.example')
        self._assign_user(project_one, self.db_user)
        project_one.invalidate_recordset()
        self.assertEqual(project_one.database_nb_users, 1)
        self.db_user.invalidate_recordset()
        self.assertIn(project_one, self.db_user.database_user_ids.mapped('project_id'))
        self.assertEqual(self.db_user.database_user_ids.mapped('login'), [self.db_user.login])
        db_user_env = self.env(user=self.db_user)
        visible = db_user_env['project.project'].search([('database_hosting', '!=', False)])
        self.assertIn(project_one, visible)
        self.assertNotIn(project_two, visible)
        self.assertFalse(db_user_env['project.project'].search([('id', '=', project_two.id)]))
        self.assertTrue(db_user_env['project.project'].browse(project_one.id).database_can_access)
        plain_env = self.env(user=self.project_user)
        self.assertFalse(plain_env['project.project'].search([
            ('id', 'in', (project_one | project_two).ids),
        ]))
        self.assertFalse(plain_env['project.project'].browse(project_one.id).user_is_database_user)
        self.assertTrue(db_user_env['project.project'].browse(project_one.id).user_is_database_user)

    def test_manage_users_invite_and_remove(self):
        project_one = self._create_database('Fleet One', 'erp.one.example')
        project_two = self._create_database('Fleet Two', 'erp.two.example')
        projects = project_one | project_two
        with patch.object(
            OdooDatabaseApi,
            'invite_users',
            return_value=['database.member@example.com'],
        ) as invite_mock:
            wizard = self.env['databases.manage_users.wizard'].create({
                'database_ids': [Command.set(projects.ids)],
                'mode': 'invite',
                'user_ids': [Command.set([self.db_user.id])],
            })
            action = wizard.action_invite_users()
            self.assertEqual(action.get('type'), 'ir.actions.act_window_close')
            self.assertEqual(invite_mock.call_count, 2)
            self.assertFalse(wizard.error_message, 'unexpected synchronization error')
            for project in projects:
                self.assertTrue(self.env['databases.user'].search_count([
                    ('project_id', '=', project.id),
                    ('login', '=', self.db_user.login),
                ]))
        with patch.object(
            OdooDatabaseApi,
            'remove_users',
            return_value=1,
        ) as remove_mock:
            wizard = self.env['databases.manage_users.wizard'].create({
                'database_ids': [Command.set(projects.ids)],
                'mode': 'remove',
                'user_ids': [Command.set([self.db_user.id])],
            })
            action = wizard.action_remove_users()
            self.assertEqual(action.get('type'), 'ir.actions.act_window_close')
            self.assertEqual(remove_mock.call_count, 2)
            self.assertFalse(wizard.error_message, 'unexpected synchronization error')
            self.assertFalse(self.env['databases.user'].search_count([
                ('project_id', 'in', projects.ids),
                ('login', '=', self.db_user.login),
            ]))

    def test_self_revocation_guards(self):
        project = self._create_database('Fleet One', 'erp.one.example')
        self._assign_user(project, self.manager)
        other_row = self._assign_user(project, self.db_user)
        manager_env = self.env(user=self.manager)
        with self.assertRaises(UserError):
            manager_env.user.action_remove_from_all_database()
        own_row = manager_env['databases.user'].search([('login', '=', self.manager.login)])
        with self.env.cr.savepoint(), self.assertRaises(UserError):
            own_row.unlink()
        with self.assertRaises(UserError):
            manager_env['databases.user'].browse(other_row.id).with_user(self.db_user).action_remove_users()
        self.db_user.with_user(self.admin).action_remove_from_all_database()
        self.assertFalse(other_row.exists())
        self.assertTrue(own_row.exists())

    def test_synchronization_wizard_and_kpis(self):
        project_one = self._create_database('Fleet One', 'erp.one.example')
        project_two = self._create_database('Fleet Two', 'erp.two.example')
        remote_users = [
            {
                'name': 'Remote User',
                'login': 'remote.user@example.com',
                'login_date': '2026-01-02 03:04:05',
            },
        ]
        with patch.object(
            OdooDatabaseApi,
            'list_internal_users',
            return_value=remote_users,
        ), patch.object(
            OdooDatabaseApi,
            'get_kpi_summary',
            return_value={'documents': 7, 'draft_entries': 2, 'tax_returns': 1},
        ), patch.object(
            OdooDatabaseApi,
            'get_database_uuid',
            return_value='remote-uuid',
        ):
            wizard = self.env['databases.synchronization.wizard'].create({
                'database_ids': [Command.set((project_one | project_two).ids)],
            })
            self.assertTrue(wizard._do_synchronize())
            self.assertFalse(wizard.error_message, 'unexpected synchronization error')
            self.assertEqual(wizard.created_database_ids, project_one | project_two)
            for project in project_one | project_two:
                project.invalidate_recordset(list(project._fields))
                self.assertEqual(project.database_nb_documents, 7)
                self.assertEqual(project.database_nb_synchro_errors, 0)
                self.assertTrue(project.database_last_synchro)
                self.assertTrue(self.env['databases.user'].search_count([
                    ('project_id', '=', project.id),
                    ('login', '=', 'remote.user@example.com'),
                ]))
                self.assertEqual(project.database_kpi_properties.get('kpi_documents'), 7)
            self.assertTrue(wizard.new_properties)
            wizard.action_add_metrics_to_dashboard()

    def test_synchronization_error_handling(self):
        project = self._create_database('Fleet Error', 'erp.error.example')
        with patch.object(
            OdooDatabaseApi,
            'list_internal_users',
            side_effect=ApiError('host unreachable'),
        ):
            wizard = self.env['databases.synchronization.wizard'].create({
                'database_ids': [Command.set(project.ids)],
            })
            self.assertFalse(wizard._do_synchronize())
            self.assertIn('host unreachable', wizard.error_message)
            project.invalidate_recordset(list(project._fields))
            self.assertEqual(project.database_nb_synchro_errors, 1)
        with patch.object(OdooDatabaseApi, 'list_internal_users', return_value=[]), patch.object(
            OdooDatabaseApi,
            'get_kpi_summary',
            return_value={},
        ), patch.object(OdooDatabaseApi, 'get_database_uuid', return_value='uuid'):
            self.assertTrue(self.env['project.project']._cron_synchronize_all_databases())
            project.invalidate_recordset(list(project._fields))
            self.assertEqual(project.database_nb_synchro_errors, 0)

    def test_actions_and_settings(self):
        project = self._create_database('Fleet Action', 'erp.action.example')
        action = project.action_database_connect()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['url'], 'https://erp.action.example')
        self.assertEqual(project._get_connect_url(), 'https://erp.action.example')
        open_action = project.action_open_self()
        self.assertEqual(open_action['res_id'], project.id)
        invite_action = project.action_database_invite_users()
        self.assertEqual(invite_action['res_model'], 'databases.manage_users.wizard')
        remove_action = project.action_database_remove_users(default_user_ids=[self.db_user.id])
        self.assertEqual(remove_action['res_model'], 'databases.manage_users.wizard')
        self.assertTrue(self.env.ref('databases.menu_main_databases'))
        self.assertTrue(self.env.ref('databases.action_synchronize_all_databases'))
        self.assertTrue(self.env.ref('databases.action_invite_users'))
        self.assertTrue(self.env.ref('databases.action_remove_users'))
        settings = self.env['res.config.settings'].create({
            'databases_saas_single_sign_on': True,
            'databases_registry_url': 'https://registry.example.com',
            'databases_apikey': 'registry-secret',
        })
        settings.execute()
        self.assertTrue(self.env['ir.config_parameter'].sudo().get_bool(
            'databases.saas_single_sign_on'
        ))
        self.assertEqual(
            self.env['ir.config_parameter'].sudo().get_str('databases.registry_url'),
            'https://registry.example.com',
        )

    def test_project_template_wizard_fields(self):
        template = self._create_database(
            'Template Database',
            'template.example',
            is_template=True,
        )
        self.env['project.task'].create({
            'name': 'Template Task',
            'project_id': template.id,
        })
        wizard = self.env['project.template.create.wizard'].with_context(
            template_id=template.id,
        ).create({
            'name': 'Created From Template',
            'database_hosting': 'saas',
            'database_url': 'created.example',
            'database_name': 'created_db',
            'database_api_login': 'api@example.com',
            'database_api_key': 'template-secret',
        })
        self.assertIn('database_hosting', wizard._get_template_whitelist_fields())
        project = wizard._create_project_from_template()
        self.assertEqual(project.database_hosting, 'saas')
        self.assertEqual(project.database_url, 'https://created.example')
        self.assertEqual(project.database_name, 'created_db')
        self.assertEqual(project.database_api_login, 'api@example.com')
        self.assertEqual(project.database_api_key, '*' * 40)

    def test_api_client_json2_fallback_and_errors(self):
        project = self._create_database('Fleet API', 'erp.api.example')
        project.write({'database_api_key': 'api-secret', 'database_api_login': 'api@example.com'})
        api = OdooDatabaseApi(project)
        with patch('odoo.addons.databases.api.requests.post') as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {
                'jsonrpc': '2.0',
                'result': [{'id': 1, 'name': 'A', 'login': 'a@example.com'}],
                'id': 1,
            }
            result = api.list_internal_users()
            self.assertEqual(result[0]['login'], 'a@example.com')
            called_url = post.call_args.args[0]
            self.assertIn('/json/2/res.users/search_read', called_url)
            headers = post.call_args.kwargs['headers']
            self.assertEqual(headers['Authorization'], 'bearer api-secret')
        api = OdooDatabaseApi(project)
        with patch('odoo.addons.databases.api.requests.post') as post, patch.object(
            OdooDatabaseXmlrpcApi,
            '_call',
            return_value=[{'id': 2, 'name': 'B', 'login': 'b@example.com'}],
        ) as xmlrpc_call:
            post.return_value.status_code = 404
            result = api.list_internal_users()
            self.assertEqual(result[0]['login'], 'b@example.com')
            self.assertEqual(post.call_count, 1)
            self.assertTrue(xmlrpc_call.called)
        api = OdooDatabaseApi(project)
        with patch(
            'odoo.addons.databases.api.requests.post',
            side_effect=requests.ConnectionError('unreachable'),
        ):
            with self.assertRaises(ApiError):
                api.get_database_uuid()

    def test_api_client_operations_build_remote_calls(self):
        project = self._create_database('Fleet API Ops', 'erp.api.example')
        project.write({'database_api_key': 'api-secret', 'database_api_login': 'api@example.com'})
        api = OdooDatabaseApi(project)
        with patch.object(OdooDatabaseApi, '_call', side_effect=[0, 1]) as call:
            api.invite_users(['new@example.com'])
            self.assertEqual(call.call_args_list[0].args[:2], ('res.users', 'search_count'))
            self.assertEqual(call.call_args_list[1].args[:2], ('res.users', 'create'))
        with patch.object(OdooDatabaseApi, '_call', side_effect=[[{'id': 9}], 1]) as call:
            self.assertEqual(api.remove_users(['old@example.com']), 1)
            self.assertEqual(call.call_args_list[0].args[:2], ('res.users', 'search_read'))
            self.assertEqual(call.call_args_list[1].args[:2], ('res.users', 'unlink'))
        with patch.object(OdooDatabaseApi, '_call', return_value='generated-key') as call:
            self.assertEqual(api.create_api_key('Fleet', 'rpc'), 'generated-key')
            self.assertEqual(call.call_args.args[:2], ('res.users.apikeys', '_generate'))

    def test_ui_view_architectures(self):
        project_form = self.env['project.project'].get_view(view_type='form')['arch']
        for token in (
            'name="database"',
            'name="database_kpis"',
            'database_api_key',
            'database_user_ids',
            'action_database_synchronize',
            'database_kpi_properties',
            'string="Fetch"',
            'name="database_fetch_documents"',
        ):
            self.assertIn(token, project_form)
        user_form = self.env['res.users'].get_view(
            view_id=self.env.ref('base.view_users_form').id,
            view_type='form',
        )['arch']
        for token in (
            'name="databases"',
            'action_remove_from_all_database',
            'database_user_ids',
            'Revoke all access',
        ):
            self.assertIn(token, user_form)
        list_view = self.env.ref('databases.view_databases_project_list')
        list_arch = self.env['project.project'].get_view(
            view_id=list_view.id,
            view_type='list',
        )['arch']
        for token in (
            'js_class="databases_project_list"',
            'action_database_connect',
            'action_open_self',
            'database_nb_documents',
            'database_nb_users',
            'string="Invite Users"',
            'string="Remove Users"',
        ):
            self.assertIn(token, list_arch)
        wizard_arch = self.env['databases.manage_users.wizard'].get_view(
            view_type='form'
        )['arch']
        for token in ('action_invite_users', 'action_remove_users', 'user_ids'):
            self.assertIn(token, wizard_arch)
        sync_arch = self.env['databases.synchronization.wizard'].get_view(
            view_type='form'
        )['arch']
        for token in ('summary_message', 'error_message', 'action_add_metrics_to_dashboard'):
            self.assertIn(token, sync_arch)
        settings_arch = self.env['res.config.settings'].get_view(view_type='form')['arch']
        for token in (
            'databases_project_template_id',
            'databases_saas_single_sign_on',
            'databases_registry_url',
            'logo="/databases/static/description/icon.svg"',
        ):
            self.assertIn(token, settings_arch)
        for xmlid in (
            'databases.menu_main_databases',
            'databases.menu_databases',
            'databases.menu_tasks',
            'databases.menu_reporting',
            'databases.menu_configuration',
        ):
            self.assertTrue(self.env.ref(xmlid))
