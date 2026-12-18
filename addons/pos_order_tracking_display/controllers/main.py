# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request
from odoo.tools import consteq
from werkzeug.exceptions import NotFound


class PosOrderTrackingDisplay(http.Controller):  # pos-otd
    def _resolve_display(self, access_token):
        if not access_token:
            return None
        display = request.env['pos.prep.display'].sudo().search(
            [('access_token', '=', access_token)], limit=1
        )
        if not display or not consteq(display.access_token or '', access_token):
            return None
        return display

    @http.route(
        ['/pos-order-tracking/', '/pos-order-tracking'], auth='public', type='http', website=True
    )
    def order_tracking_page(self, access_token=None, **kwargs):
        display = self._resolve_display(access_token)
        if not display:
            return request.not_found()
        session_info = {
            'user_context': {'lang': request.env.user.lang or 'en_US'},
            **request.env['ir.http'].get_frontend_session_info(),
            'bus_info': request.env['ir.http']._get_bus_session_info(),
        }
        return request.render('pos_order_tracking_display.index', {
            'display': display,
            'access_token': display.access_token,
            'auto_clear': display.auto_clear,
            'clear_time_interval': display.clear_time_interval,
            'initial_data': display._get_pos_orders(),
            'session_info': session_info,
            'debug': request.session.debug,
        })

    @http.route('/pos-order-tracking/get_orders', auth='public', type='jsonrpc', website=True)
    def order_tracking_get_orders(self, id=None, access_token=None, **kwargs):
        display = self._resolve_display(access_token)
        if not display:
            raise NotFound()
        if id is not None and str(display.id) != str(id):
            raise NotFound()
        return {'orders': display._get_pos_orders()}

