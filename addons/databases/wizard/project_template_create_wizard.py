# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

from ..models.project_project import DATABASE_HOSTING_SELECTION


class ProjectTemplateCreateWizard(models.TransientModel):
    _inherit = 'project.template.create.wizard'

    database_hosting = fields.Selection(DATABASE_HOSTING_SELECTION, string='Hosting')
    database_name = fields.Char(string='Database Name')
    database_url = fields.Char(string='Database URL')
    database_api_login = fields.Char(string='Database API Login')
    database_api_key = fields.Char(string='Database API Key')
    database_fetch_documents = fields.Boolean(string='Documents', default=True)
    database_fetch_draft_entries = fields.Boolean(string='Draft Journal Entries', default=True)
    database_fetch_tax_returns = fields.Boolean(string='Tax Returns', default=True)

    def _get_template_whitelist_fields(self):
        return super()._get_template_whitelist_fields() + [
            'database_hosting',
            'database_name',
            'database_url',
            'database_api_login',
            'database_api_key',
            'database_fetch_documents',
            "database_fetch_draft_entries",
            'database_fetch_tax_returns',
        ]
