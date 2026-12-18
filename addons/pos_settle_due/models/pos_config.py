# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

from .common import user_has_settle_due_access


class PosConfig(models.Model):
    _inherit = 'pos.config'

    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if not read_records or not user_has_settle_due_access(self.env):
            return read_records
        view = self.env.ref('pos_settle_due.due_account_move_list_view', raise_if_not_found=False)
        if view:
            read_records[0]['_due_account_move_list_view_id'] = view.id
            read_records[0]['due_account_move_list_view_id'] = view.id
        return read_records