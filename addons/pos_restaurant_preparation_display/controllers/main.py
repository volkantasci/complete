# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request  # pdis-bridge


class RestaurantPrepDisplayController(http.Controller):  # pos-rpd
    @http.route('/pos/preparation-display/apply-stage', auth='user', type='jsonrpc')
    def apply_stage(self, line_pairs):  # pdis-bridge
        request.env['pos.prep.line'].apply_stage_from_source(line_pairs or [])  # pdis-bridge
        return {'ok': True}

    @http.route('/pos/preparation-display/fire-course', auth='user', type='jsonrpc')
    def fire_course(self, order_id, course_id):  # pdis-bridge
        request.env['pos.prep.order'].fire_course(order_id, course_id)  # pdis-bridge
        return {'ok': True}

