# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosConfig(models.Model):  # pos-rpd
    _inherit = 'pos.config'

    @api.model
    def _load_pos_preparation_data_fields(self):
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):
            base = parent._load_pos_preparation_data_fields()
        else:
            base = []
        return list(base) + ['use_course_allocation']

    @api.model
    def _init_preparation_display_data(self):
        main_ref = 'pos_restaurant.pos_config_main_restaurant'
        main_config = self.env.ref(main_ref, raise_if_not_found=False)
        if not main_config:
            return False
        existing = self.env['pos.prep.display'].search(
            [('pos_config_ids', 'in', main_config.ids)], limit=1
        )
        if existing:
            return existing
        defaults = (
            ('To cook', '#C8C9CB', 10),  # pos-rpd
            ('Ready', '#60A8FF', 5),
            ('Completed', '#59C629', 0),
        )
        stages = self.env['pos.prep.stage']
        for label, hex_color, alert in defaults:
            stages |= self.env['pos.prep.stage'].create({
                'name': label,
                'color': hex_color,
                'alert_timer': alert,
            })
        return self.env['pos.prep.display'].create({
            'name': 'Kitchen Display',  # pos-rpd
            'company_id': main_config.company_id.id,
            'pos_config_ids': [(6, 0, main_config.ids)],
            'stage_ids': [(6, 0, stages.ids)],
        })

    @api.model
    def load_onboarding_restaurant_scenario(self, with_demo_data=True):
        result = super().load_onboarding_restaurant_scenario(with_demo_data=with_demo_data)
        self._init_preparation_display_data()
        return result

    def _load_preparation_display_data(self):
        self.ensure_one()
        return {
            'use_course_allocation': self.use_course_allocation,
            'module_pos_restaurant': self.module_pos_restaurant,
        }
