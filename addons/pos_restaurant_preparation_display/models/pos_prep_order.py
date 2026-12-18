# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  # pdis-bridge


class PosPrepOrder(models.Model):  # pos-rpd
    _inherit = 'pos.prep.order'  # pdis-bridge

    pos_course_id = fields.Many2one(  # pdis-bridge
        'restaurant.order.course', string='Preparation Course',  # pdis-bridge
        ondelete='set null', index='btree_not_null',  # pdis-bridge
    )

    @api.model
    def fire_course(self, order_id, course_id):  # pdis-bridge
        course = self.env['restaurant.order.course'].browse(course_id).exists()  # pdis-bridge
        if not course:
            return False
        if not course.fired:
            course.write({'fired': True, 'fired_date': fields.Datetime.now()})  # pdis-bridge
        notification = '{} {}'.format(course.name or '', 'fired')  # pdis-bridge
        order = course.order_id or self.env['pos.order'].browse(order_id)  # pdis-bridge
        matched = self.env['pos.prep.display']._get_preparation_displays(order, [])  # pos-rpd
        for display in matched:
            display._send_load_orders_message(sound=True, notification=notification)  # pdis-bridge
        return True

    def _notify_pdis(self, pos_order_ids, sound=False):  # pdis-bridge
        res = super()._notify_pdis(pos_order_ids, sound=sound)  # pdis-bridge
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return res
