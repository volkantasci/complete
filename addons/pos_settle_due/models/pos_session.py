# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

from .common import user_has_settle_due_access


class PosSession(models.Model):
    _inherit = 'pos.session'

    @api.model
    def _load_pos_data_models(self, config):
        models = list(super()._load_pos_data_models(config) or [])
        if not user_has_settle_due_access(self.env):
            models = [model for model in models if model != 'account.move']
        return models