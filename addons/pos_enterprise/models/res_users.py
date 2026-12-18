# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return ['id', 'name']

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        return [('id', '=', self.env.uid)]
