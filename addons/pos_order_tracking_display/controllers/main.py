# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request  # pdis-bridge
from odoo.tools import consteq  # pdis-bridge
from werkzeug.exceptions import NotFound  # pdis-bridge


class PosOrderTrackingDisplay(http.Controller):  # pos-otd
    def _resolve_display(self, access_token):  # pdis-bridge
        if not access_token:
            return None
        display = request.env['pos.prep.display'].sudo().search(  # pdis-bridge
            [('access_token', '=', access_token)], limit=1  # pdis-bridge
        )
        if not display or not consteq(display.access_token or '', access_token):  # pdis-bridge
            return None
        return display

    @http.route(
        ['/pos-order-tracking/', '/pos-order-tracking'], auth='public', type='http', website=True
    )
    def order_tracking_page(self, access_token=None, **kwargs):  # pdis-bridge
        display = self._resolve_display(access_token)  # pdis-bridge
        if not display:
            return request.not_found()  # pdis-bridge
        session_info = {
            'user_context': {'lang': request.env.user.lang or 'en_US'},  # pdis-bridge
            **request.env['ir.http'].get_frontend_session_info(),  # pdis-bridge
            'bus_info': request.env['ir.http']._get_bus_session_info(),  # pdis-bridge
        }
        return request.render('pos_order_tracking_display.index', {  # pdis-bridge
            'display': display,
            'access_token': display.access_token,  # pdis-bridge
            'auto_clear': display.auto_clear,  # pdis-bridge
            'clear_time_interval': display.clear_time_interval,  # pdis-bridge
            'initial_data': display._get_pos_orders(),  # pdis-bridge
            'session_info': session_info,  # pdis-bridge
            'debug': request.session.debug,  # pdis-bridge
        })

    @http.route('/pos-order-tracking/get_orders', auth='public', type='jsonrpc', website=True)
    def order_tracking_get_orders(self, id=None, access_token=None, **kwargs):  # pdis-bridge
        display = self._resolve_display(access_token)  # pdis-bridge
        if not display:
            raise NotFound()
        if id is not None and str(display.id) != str(id):  # pdis-bridge
            raise NotFound()
        return {'orders': display._get_pos_orders()}  # pdis-bridge

