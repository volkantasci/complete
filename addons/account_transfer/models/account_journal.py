# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class CompleteTransferJournal(models.Model):
    _inherit = 'account.journal'

    @api.ondelete(at_uninstall=False)
    def _unlink_cascade_transfer_model(self) -> None:
        if self.env.context.get('force_delete'):
            transfer_models = self.env['account.transfer.model'].search([
                ('journal_id', 'in', self.ids),
            ])
            transfer_models.unlink()