# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Vendor-neutral client for synchronizing self-hosted client databases.

The client speaks the standard Odoo JSON-2 endpoint when the remote server
provides it and transparently falls back to the standard XML-RPC endpoints.
"""
from __future__ import annotations

import logging
import xmlrpc.client

import requests

_logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Raised when a remote database rejects a request or cannot be reached."""


class FallbackToXmlrpc(
    Exception,
):
    """Raised when the remote server does not expose the JSON-2 endpoint."""


class _DatabaseApiOperations:
    """Shared high-level operations for both transports."""

    database = None
    timeout = 5

    def _call(self, model, method, args=None, kwargs=None):
        raise NotImplementedError

    def _model_exists(self, model_name):
        domain = [('model', '=', model_name)]
        return bool(
            self._call(
                'ir.model',
                'search_count',
                args=[domain],
                kwargs={'domain': domain},
            )
        )

    def list_internal_users(self) -> list:
        domain = [('share', '=', False), ('active', '=', True)]
        fields = ['id', 'name', 'login', 'login_date']
        return self._call(
            'res.users',
            'search_read',
            args=[domain, fields],
            kwargs={'domain': domain, 'fields': fields},
        ) or []

    def create_api_key(self, name, scope='rpc'):
        expiration_date = False
        return self._call(
            'res.users.apikeys',
            '_generate',
            args=[scope, name, expiration_date],
            kwargs={'scope': scope, 'name': name, 'expiration_date': expiration_date},
        )

    def get_database_uuid(self):
        value = self._call(
            'ir.config_parameter',
            'get_str',
            args=['database.uuid'],
            kwargs={'key': 'database.uuid'},
        )
        if value:
            return value
        domain = [('key', '=', 'database.uuid')]
        records = self._call(
            'ir.config_parameter',
            'search_read',
            args=[domain, ['value']],
            kwargs={'domain': domain, 'fields': ['value']},
        )
        return records[0].get('value') if records else False

    def get_kpi_summary(self):
        summary = {}
        database = self.database
        if database.database_fetch_documents and self._model_exists('documents.document'):
            summary['documents'] = self._call(
                'documents.document',
                'search_count',
                args=[[]],
                kwargs={'domain': []},
            )
        if database.database_fetch_draft_entries and self._model_exists('account.move'):
            domain = [('state', '=', 'draft')]
            summary['draft_entries'] = self._call(
                'account.move',
                'search_count',
                args=[domain],
                kwargs={'domain': domain},
            )
        if database.database_fetch_tax_returns:
            for model_name in ('account.return', 'account.tax.return'):
                if self._model_exists(model_name):
                    domain = [('state', '=', 'draft')]
                    summary['tax_returns'] = self._call(
                        model_name,
                        'search_count',
                        args=[domain],
                        kwargs={'domain': domain},
                    )
                    break
        return summary

    def invite_users(self, emails: list[str]) -> list[str]:
        invitations = []
        for email in emails or []:
            email = (email or '').strip()
            if not email:
                continue
            domain = [('login', '=', email)]
            existing = self._call(
                'res.users',
                'search_count',
                args=[domain],
                kwargs={'domain': domain},
            )
            if not existing:
                vals = {
                    'login': email,
                    'email': email,
                    'name': email.split('@', 1)[0],
                }
                self._call(
                    'res.users',
                    'create',
                    args=[[vals]],
                    kwargs={'vals_list': [vals]},
                )
            invitations.append(email)
        return invitations

    def remove_users(self, logins: list[str]) -> int:
        logins = [login for login in (logins or []) if login]
        if not logins:
            return 0
        domain = [('login', 'in', logins), ('share', '=', False)]
        users = self._call(
            'res.users',
            'search_read',
            args=[domain, ['id']],
            kwargs={'domain': domain, 'fields': ['id']},
        )
        user_ids = [user['id'] for user in users or [] if user.get('id')]
        if not user_ids:
            return 0
        self._call(
            'res.users',
            'unlink',
            args=[user_ids],
            kwargs={'ids': user_ids},
        )
        return len(user_ids)


class OdooDatabaseXmlrpcApi(_DatabaseApiOperations):
    """XML-RPC transport for a client database."""

    def __init__(self, database, timeout=5):
        self.database = database.sudo() if hasattr(database, 'sudo') else database
        self.timeout = timeout
        self.url = (getattr(self.database, 'database_url', False) or '').rstrip('/')
        self.db = getattr(self.database, 'database_name', False) or False
        self.login = getattr(self.database, 'database_api_login', False) or ''
        self.password = (
            self.database._get_api_key_value()
            if hasattr(self.database, '_get_api_key_value')
            else ''
        )
        self._uid = None

    def _proxy(self, path):
        if not self.url:
            raise ApiError('No database URL is configured.')
        return xmlrpc.client.ServerProxy(f'{self.url}{path}', allow_none=True)

    def authenticate(self):
        if self._uid:
            return self._uid
        common = self._proxy('/xmlrpc/2/common')
        try:
            uid = common.authenticate(self.db, self.login, self.password, {})
        except Exception as exc:
            raise ApiError(str(exc)) from exc
        if not uid:
            raise ApiError(f'Authentication failed for {self.url}.')
        self._uid = uid
        return uid

    def _call(self, model, method, args=None, kwargs=None):
        uid = self.authenticate()
        proxy = self._proxy('/xmlrpc/2/object')
        try:
            return proxy.execute_kw(
                self.db,
                uid,
                self.password,
                model,
                method,
                args or [],
                kwargs or {},
            )
        except xmlrpc.client.Fault as exc:
            raise ApiError(exc.faultString or str(exc)) from exc
        except Exception as exc:
            raise ApiError(str(exc)) from exc


class OdooDatabaseApi(_DatabaseApiOperations):
    """JSON-2 first transport with transparent XML-RPC fallback."""

    def __init__(self, database, timeout=5):
        self.database = database.sudo() if hasattr(database, 'sudo') else database
        self.timeout = timeout
        self.url = (getattr(self.database, 'database_url', False) or '').rstrip('/')
        self.db = getattr(self.database, 'database_name', False) or False
        self.login = getattr(self.database, 'database_api_login', False) or ''
        self.password = (
            self.database._get_api_key_value()
            if hasattr(self.database, '_get_api_key_value')
            else ''
        )
        self._xmlrpc = None
        self._use_xmlrpc = False

    def _json_call(self, model, method, kwargs):
        if not self.url:
            raise ApiError('No database URL is configured.')
        headers = {
            'Authorization': f'bearer {self.password}',
            'Content-Type': 'application/json',
        }
        if self.db:
            headers['X-Odoo-Database'] = self.db
        try:
            response = requests.post(
                f'{self.url}/json/2/{model}/{method}',
                json=kwargs or {},
                headers=headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise ApiError(str(exc)) from exc
        if response.status_code in (404, 405, 501):
            raise FallbackToXmlrpc()
        if response.status_code >= 400:
            raise ApiError(f'Remote database returned HTTP {response.status_code}.')
        try:
            payload = response.json()
        except ValueError as exc:
            raise ApiError('Remote database returned an invalid response.') from exc
        if isinstance(payload, dict):
            if payload.get('jsonrpc') == '2.0' and 'error' in payload:
                error = payload.get('error') or {}
                message = error.get('message') if isinstance(error, dict) else str(error)
                raise ApiError(message or 'Remote database returned an error.')
            if 'result' in payload and (payload.get('jsonrpc') or len(payload) == 1):
                return payload['result']
        return payload

    def _get_xmlrpc(self):
        if not self._xmlrpc:
            self._xmlrpc = OdooDatabaseXmlrpcApi(self.database, timeout=self.timeout)
        return self._xmlrpc

    def _call(self, model, method, args=None, kwargs=None):
        if not self._use_xmlrpc:
            try:
                return self._json_call(model, method, kwargs or {})
            except FallbackToXmlrpc:
                self._use_xmlrpc = True
        return self._get_xmlrpc()._call(model, method, args=args, kwargs=kwargs)
