# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPrepDisplay(models.Model):  # pos-rpd
    _inherit = 'pos.prep.display'

    @api.model
    def _load_preparation_data_models(self):
        models_list = super()._load_preparation_data_models()
        for extra in ('restaurant.table', 'restaurant.order.course', 'restaurant.floor'):
            if extra not in models_list:
                models_list.append(extra)
        return models_list

    @api.model
    def _get_preparation_display_order_additional_info(self, prep_orders):
        info = super()._get_preparation_display_order_additional_info(prep_orders)
        courses = prep_orders.mapped('pos_order_id.course_ids')
        if courses:
            info['restaurant.order.course'] = courses.read(
                ['name', 'fired', 'fired_date', 'index', 'uuid'], load=False
            )
        tables = prep_orders.mapped('pos_order_id.table_id')
        if tables:
            info['restaurant.table'] = tables.read(['table_number', 'floor_id'], load=False)
        return info
