# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


def _record_ids(value):
    if not value:
        return []
    if hasattr(value, 'ids'):
        return value.ids
    return [record.get('id') if isinstance(record, dict) else record for record in value]


class RestaurantFloor(models.Model):  # pos-rpd
    _inherit = 'restaurant.floor'  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis-bridge
        config_ids = _record_ids(data.get('pos.config'))  # pdis-bridge
        if config_ids:
            return [('pos_config_ids', 'in', config_ids)]  # pdis-bridge
        return super()._load_pos_preparation_data_domain(data)  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):  # pdis-bridge
        return ['name']


class RestaurantTable(models.Model):  # pos-rpd
    _inherit = 'restaurant.table'  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis-bridge
        floor_ids = _record_ids(data.get('restaurant.floor'))  # pdis-bridge
        if floor_ids:
            return [('floor_id', 'in', floor_ids)]  # pdis-bridge
        return super()._load_pos_preparation_data_domain(data)  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):  # pdis-bridge
        return ['id', 'table_number', 'floor_id']  # pdis-bridge


class RestaurantOrderCourse(models.Model):  # pos-rpd
    _inherit = 'restaurant.order.course'  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis-bridge
        prep_orders = data.get('pos.prep.order')  # pdis-bridge
        if prep_orders:
            order_ids = prep_orders.mapped('pos_order_id').ids  # pdis-bridge
            return [('order_id', 'in', order_ids)]  # pdis-bridge
        return super()._load_pos_preparation_data_domain(data)  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):  # pdis-bridge
        return ['name', 'fired', 'fired_date', 'index', 'uuid']  # pdis-bridge
