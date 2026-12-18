# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class PosPreparationDisplayResetWizard(models.TransientModel):  # pdis
    _name = 'pos.preparation.display.reset.wizard'  # pdis
    _description = 'Reset Preparation Display Wizard'

    prep_display_id = fields.Many2one('pos.prep.display', string='Preparation Display')

    def reset_all_orders(self):
        self.ensure_one()
        display = self.prep_display_id or self.env['pos.prep.display'].browse(
            self.env.context.get('prep_display_id')
        )
        if display:
            display.reset()
        return {'type': 'ir.actions.act_window_close'}
