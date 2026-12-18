# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PosPrepOrder(models.Model):  # pos-rpd
    _inherit = 'pos.prep.order'

    pos_course_id = fields.Many2one(
        'restaurant.order.course', string='Preparation Course',
        ondelete='set null', index='btree_not_null',
    )

    @api.model
    def fire_course(self, order_id, course_id):
        course = self.env['restaurant.order.course'].browse(course_id).exists()
        if not course:
            return False
        if not course.fired:
            course.write({'fired': True, 'fired_date': fields.Datetime.now()})
        notification = '{} {}'.format(course.name or '', 'fired')
        order = course.order_id or self.env['pos.order'].browse(order_id)
        matched = self.env['pos.prep.display']._get_preparation_displays(order, [])  # pos-rpd
        for display in matched:
            display._send_load_orders_message(sound=True, notification=notification)
        return True

    def _notify_pdis(self, pos_order_ids, sound=False):
        res = super()._notify_pdis(pos_order_ids, sound=sound)
        self.env['pos.prep.display']._send_orders_to_customer_display()
        return res
