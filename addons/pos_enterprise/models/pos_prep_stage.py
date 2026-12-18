# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PosPrepStage(models.Model):  # pdis
    _name = 'pos.prep.stage'
    _description = 'Preparation Stage'
    _order = 'sequence, id'
    _inherit = ['pos.load.mixin']

    name = fields.Char(string='Name', required=True)
    color = fields.Char(string='Color', default='#C8C9CB')
    alert_timer = fields.Integer(string='Alert Timer (minutes)', default=0)
    sequence = fields.Integer(string='Sequence', default=1)
    prep_display_ids = fields.Many2many(
        'pos.prep.display', 'pos_prep_stage_display_rel',
        'stage_id', 'display_id', string='Preparation Displays',
    )

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        displays = data.get('pos.prep.display')
        if not displays:
            return []
        return [('id', 'in', displays.stage_ids.ids)]

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return ['id', 'name', 'color', 'alert_timer', 'sequence']

    @api.model
    def _load_pos_data_domain(self, data):
        return []

    @api.model
    def _load_pos_data_fields(self, config):
        return ['id', 'name', 'color', 'alert_timer', 'sequence']
