# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.exceptions import UserError


class CompleteTransferMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.constrains('tax_ids')
    def _check_auto_transfer_line_ids_tax(self) -> None:
        for line in self:
            if line.tax_ids and line.move_id.transfer_model_id:
                raise UserError(_(
                    "You cannot add taxes on the lines of a transfer generated "
                    "by a transfer model."))