# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    databases_project_template_id = fields.Many2one('project.project',
        string='Project Template',
        domain="[('is_template', '=', True)]",
    )
    databases_saas_single_sign_on = fields.Boolean(string='SaaS SSO Auto-login',
        config_parameter='databases.saas_single_sign_on',
    )
    databases_registry_url = fields.Char(
        string='Fleet Registry URL',
        config_parameter='databases.registry_url',
    )
    databases_apikey = fields.Char(string='Fleet Registry API Key',
        config_parameter='databases.apikey',
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        template_id = self.env['ir.config_parameter'].sudo().get_str(
            'databases.project_template_id'
        )
        res['databases_project_template_id'] = (
            int(template_id) if template_id and str(template_id).isdigit() else False
        )
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_str(
            'databases.project_template_id',
            self.databases_project_template_id.id or False,
        )
