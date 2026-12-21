# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlencode, urlparse

from odoo import Command, tools
from odoo.addons.databases.api import OdooDatabaseApi
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDatabasesAuth(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'SSO User',
            'login': 'sso.user',
            'email': 'sso.user@example.com',
            'group_ids': [Command.set([cls.env.ref('databases.group_databases_user').id])],
        })
        cls.project = cls.env['project.project'].sudo().create({
            'name': 'SaaS Fleet',
            'database_hosting': 'saas',
            'database_url': 'saas.fleet.example',
            'database_name': 'saas_db',
            'database_api_login': 'api@example.com',
        })
        cls.project.write({'database_api_key': 'saas-secret-key'})
        cls.db_user = cls.env['databases.user'].sudo().create({
            'project_id': cls.project.id,
            'name': cls.user.name,
            'login': cls.user.login,
        })
        cls.icp = cls.env['ir.config_parameter'].sudo()
        cls.icp.set_str('web.base.url', 'http://localhost:8069')
        cls.icp.set_str('database.uuid', 'local-database-uuid')

    def tearDown(self):
        self.icp.set_str('databases_auth.oauth_provider_url', False)
        self.icp.set_bool('databases.saas_single_sign_on', False)
        super().tearDown()

    def test_oauth_action_and_direct_fallback(self):
        self.assertFalse(self.user._get_action_retrieve_oauth(self.project.id))
        action = self.project.action_database_connect()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['url'], 'https://saas.fleet.example')
        self.icp.set_str('databases_auth.oauth_provider_url', 'https://idp.example.com')
        self.assertEqual(
            self.project.action_database_connect()['url'],
            'https://saas.fleet.example',
        )
        self.icp.set_bool('databases.saas_single_sign_on', True)
        oauth_action = self.user._get_action_retrieve_oauth(self.project.id)
        self.assertEqual(oauth_action['type'], 'ir.actions.act_url')
        parsed = urlparse(oauth_action['url'])
        self.assertEqual(parsed.scheme, 'https')
        self.assertEqual(parsed.netloc, 'idp.example.com')
        self.assertEqual(parsed.path, '/authorize')
        query = parse_qs(parsed.query)
        self.assertEqual(query['redirect_uri'][0], 'http://localhost:8069/databases/auth')
        payload = tools.verify_hash_signed(
            self.env,
            'databases_auth_state',
            query['state'][0],
        )
        self.assertEqual(payload['r'], self.project.id)
        self.assertTrue(self.user._databases_auth_check_signup_token(payload['t']))
        self.assertEqual(
            self.user._databases_auth_tokeninfo_url(),
            'https://idp.example.com/tokeninfo',
        )
        connect_action = self.project.action_database_connect()
        self.assertEqual(connect_action['type'], 'ir.actions.act_url')
        self.assertIn('https://idp.example.com/authorize?', connect_action['url'])
        self.icp.set_bool('databases.saas_single_sign_on', False)
        self.assertEqual(
            self.project.action_database_connect()['url'],
            'https://saas.fleet.example',
        )

    def test_set_user_oauth_propagation(self):
        self.user.sudo().write({'databases_sso_uid': 'sso-uid-42'})
        with patch.object(
            OdooDatabaseApi,
            '_call',
            side_effect=[[{'id': 7}], True],
        ) as call_mock:
            self.assertTrue(OdooDatabaseApi(self.project).set_user_oauth(self.db_user))
            self.assertEqual(call_mock.call_args_list[0].args[:2], ('res.users', 'search'))
            self.assertEqual(call_mock.call_args_list[1].args[:2], ('res.users', 'write'))
            write_vals = call_mock.call_args_list[1].kwargs['kwargs']['vals']
            self.assertEqual(write_vals['oauth_uid'], 'sso-uid-42')
        with patch.object(OdooDatabaseApi, 'set_user_oauth', return_value=True) as oauth_mock:
            self.assertTrue(self.project._set_oauth_to_remote_db(self.user))
            self.assertEqual(oauth_mock.call_count, 1)

    def test_manage_users_oauth_propagation(self):
        self.user.sudo().write({'databases_sso_uid': 'sso-uid-42'})
        wizard = self.env['databases.manage_users.wizard'].create({
            'database_ids': [Command.set(self.project.ids)],
            'mode': 'invite',
            'user_ids': [Command.set([self.user.id])],
        })
        with patch.object(
            type(self.env['databases.manage_users.wizard']),
            '_set_remote_oauth_id',
            return_value=True,
        ) as remote_mock:
            self.assertTrue(wizard._set_oauth_to_remote_dbs())
            self.assertEqual(remote_mock.call_count, 1)

    def test_settings_provider_parameter(self):
        settings_arch = self.env['res.config.settings'].get_view(view_type='form')['arch']
        self.assertIn('databases_auth_oauth_provider_url', settings_arch)
        self.assertIn('databases_auth_oauth_client_id', settings_arch)
        settings = self.env['res.config.settings'].create({
            'databases_auth_oauth_provider_url': 'https://idp.settings.example',
            'databases_auth_oauth_client_id': 'client-123',
        })
        settings.execute()
        self.assertEqual(
            self.icp.get_str('databases_auth.oauth_provider_url'),
            'https://idp.settings.example',
        )
        self.assertEqual(self.icp.get_str('databases_auth.oauth_client_id'), 'client-123')


@tagged('post_install', '-at_install')
class TestDatabasesAuthHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'SSO HTTP User',
            'login': 'sso.http.user',
            'password': 'sso-http-pass',
            'email': 'sso.http.user@example.com',
            'group_ids': [Command.set([cls.env.ref('databases.group_databases_user').id])],
        })
        cls.other = cls.env['res.users'].with_context(
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'Other SSO User',
            'login': 'other.sso.user',
            'email': 'other.sso.user@example.com',
            'group_ids': [Command.set([cls.env.ref('databases.group_databases_user').id])],
        })
        cls.project = cls.env['project.project'].sudo().create({
            'name': 'HTTP SaaS Fleet',
            'database_hosting': 'saas',
            'database_url': 'https://http.saas.example',
            'database_name': 'http_saas_db',
        })
        cls.env['databases.user'].sudo().create({
            'project_id': cls.project.id,
            'name': cls.user.name,
            'login': cls.user.login,
        })
        cls.icp = cls.env['ir.config_parameter'].sudo()
        cls.icp.set_str('web.base.url', 'http://localhost:8069')
        cls.icp.set_str('database.uuid', 'local-database-uuid')
        cls.icp.set_str('databases_auth.oauth_provider_url', 'https://idp.example.com')
        cls.icp.set_bool('databases.saas_single_sign_on', True)

    def _state(self, user=None):
        user = user or self.user
        action = user._get_action_retrieve_oauth(self.project.id)
        parsed = urlparse(action['url'])
        return parse_qs(parsed.query)['state'][0]

    def _mock_response(self, payload, status_code=200):
        response = MagicMock()
        response.status_code = status_code
        response.json.return_value = payload
        return response

    def _open_auth(self, state, token='good-token'):
        query = urlencode({'access_token': token, 'state': state})
        return self.url_open(
            f'/databases/auth?{query}',
            allow_redirects=False,
        )

    def test_oauth_callback_success_and_failures(self):
        self.authenticate('sso.http.user', 'sso-http-pass')
        state = self._state()
        valid_payload = {
            'audience': 'local-database-uuid',
            'email': 'sso.http.user@example.com',
            'email_verified': True,
            'user_id': 'sso-uid-valid',
        }
        with patch(
            'odoo.addons.databases_auth.controllers.main.requests.get',
            return_value=self._mock_response(valid_payload),
        ), patch.object(
            type(self.project),
            '_set_oauth_to_remote_db',
            return_value=True,
        ) as propagate_mock:
            response = self._open_auth(state)
            self.assertIn(response.status_code, (302, 303))
            self.assertIn('https://http.saas.example', response.headers['Location'])
            self.assertEqual(propagate_mock.call_count, 1)
        self.user.invalidate_recordset()
        self.assertEqual(self.user.databases_sso_uid, 'sso-uid-valid')

        state = self._state()
        with patch(
            'odoo.addons.databases_auth.controllers.main.requests.get',
            return_value=self._mock_response(valid_payload),
        ):
            self.assertEqual(
                self._open_auth('not-a-valid-state').status_code,
                403,
            )
            wrong_token_state = tools.hash_sign(
                self.env,
                'databases_auth_state',
                {
                    'r': self.project.id,
                    't': self.other._databases_auth_generate_signup_token(),
                },
                expiration_hours=1,
            )
            self.assertEqual(self._open_auth(wrong_token_state).status_code, 403)
            wrong_audience = dict(valid_payload, audience='another-database')
            with patch(
                'odoo.addons.databases_auth.controllers.main.requests.get',
                return_value=self._mock_response(wrong_audience),
            ):
                self.assertEqual(self._open_auth(state).status_code, 403)
            wrong_email = dict(valid_payload, email='other@example.com')
            with patch(
                'odoo.addons.databases_auth.controllers.main.requests.get',
                return_value=self._mock_response(wrong_email),
            ):
                self.assertEqual(self._open_auth(state).status_code, 403)
            unverified = dict(valid_payload, email_verified=False)
            with patch(
                'odoo.addons.databases_auth.controllers.main.requests.get',
                return_value=self._mock_response(unverified),
            ):
                self.assertEqual(self._open_auth(state).status_code, 403)
            invalid_tokeninfo = self._mock_response({}, status_code=401)
            with patch(
                'odoo.addons.databases_auth.controllers.main.requests.get',
                return_value=invalid_tokeninfo,
            ):
                self.assertEqual(self._open_auth(state, token='bad-token').status_code, 403)
