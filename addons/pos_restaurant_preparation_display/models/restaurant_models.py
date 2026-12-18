# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


def _record_ids(value):
    if not value:
        return []
    if hasattr(value, 'ids'):
        return value.ids
    return [record.get('id') if isinstance(record, dict) else record for record in value]


class RestaurantFloor(models.Model):  # pos-rpd
    _inherit = 'restaurant.floor'

    @api.model
    def _load_pos_preparation_data_domain(self, data):
        config_ids = _record_ids(data.get('pos.config'))
        if config_ids:
            return [('pos_config_ids', 'in', config_ids)]
        return super()._load_pos_preparation_data_domain(data)

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return ['name']


class RestaurantTable(models.Model):  # pos-rpd
    _inherit = 'restaurant.table'

    @api.model
    def _load_pos_preparation_data_domain(self, data):
        floor_ids = _record_ids(data.get('restaurant.floor'))
        if floor_ids:
            return [('floor_id', 'in', floor_ids)]
        return super()._load_pos_preparation_data_domain(data)

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return ['id', 'table_number', 'floor_id']


class RestaurantOrderCourse(models.Model):  # pos-rpd
    _inherit = 'restaurant.order.course'

    @api.model
    def _load_pos_preparation_data_domain(self, data):
        prep_orders = data.get('pos.prep.order')
        if prep_orders:
            order_ids = prep_orders.mapped('pos_order_id').ids
            return [('order_id', 'in', order_ids)]
        return super()._load_pos_preparation_data_domain(data)

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return ['name', 'fired', 'fired_date', 'index', 'uuid']
