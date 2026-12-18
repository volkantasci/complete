# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosConfig(models.Model):  # pos-rpd
    _inherit = 'pos.config'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis-bridge
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):  # pdis-bridge
            base = parent._load_pos_preparation_data_fields()  # pdis-bridge
        else:
            base = []
        return list(base) + ['use_course_allocation']  # pdis-bridge

    @api.model
    def _init_preparation_display_data(self):  # pdis-bridge
        main_ref = 'pos_restaurant.pos_config_main_restaurant'  # pdis-bridge
        main_config = self.env.ref(main_ref, raise_if_not_found=False)  # pdis-bridge
        if not main_config:
            return False
        existing = self.env['pos.prep.display'].search(  # pdis-bridge
            [('pos_config_ids', 'in', main_config.ids)], limit=1  # pdis-bridge
        )
        if existing:
            return existing
        defaults = (
            ('To cook', '#C8C9CB', 10),  # pos-rpd
            ('Ready', '#60A8FF', 5),
            ('Completed', '#59C629', 0),
        )
        stages = self.env['pos.prep.stage']  # pdis-bridge
        for label, hex_color, alert in defaults:  # pdis-bridge
            stages |= self.env['pos.prep.stage'].create({  # pdis-bridge
                'name': label,
                'color': hex_color,
                'alert_timer': alert,
            })
        return self.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'Kitchen Display',  # pos-rpd
            'company_id': main_config.company_id.id,  # pdis-bridge
            'pos_config_ids': [(6, 0, main_config.ids)],  # pdis-bridge
            'stage_ids': [(6, 0, stages.ids)],  # pdis-bridge
        })

    @api.model
    def load_onboarding_restaurant_scenario(self, with_demo_data=True):  # pdis-bridge
        result = super().load_onboarding_restaurant_scenario(with_demo_data=with_demo_data)
        self._init_preparation_display_data()  # pdis-bridge
        return result

    def _load_preparation_display_data(self):  # pdis-bridge
        self.ensure_one()
        return {
            'use_course_allocation': self.use_course_allocation,  # pdis-bridge
            'module_pos_restaurant': self.module_pos_restaurant,  # pdis-bridge
        }
