# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

from .common import user_has_settle_due_access


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def _load_pos_data_fields(self, config):
        result = list(super()._load_pos_data_fields(config) or [])
        if (
            user_has_settle_due_access(self.env)
            and 'account_use_credit_limit' not in result
        ):
            result.append('account_use_credit_limit')
        return result