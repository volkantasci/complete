# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request


class PosPreparationDisplayController(http.Controller):  # pdis
    @http.route('/pos_preparation_display/web/', auth='user', type='http', website=True)
    def preparation_display_web(self, display_id=None, **kwargs):
        display = None
        if display_id:
            try:
                display = request.env['pos.prep.display'].browse(int(display_id)).exists()
            except (TypeError, ValueError):
                display = request.env['pos.prep.display']
        if not display:
            display = request.env['pos.prep.display'].search(
                [('company_id', 'in', request.env.companies.ids)], limit=1,
            )
        if not display:
            return request.redirect('/odoo/action-pos_enterprise.action_preparation_display')
        session_info = {
            'user_context': {
                'lang': request.env.user.lang or 'en_US',
            },
            **request.env['ir.http'].get_frontend_session_info(),
            'bus_info': request.env['ir.http']._get_bus_session_info(),
            'preparation_display': {
                'id': display.id,
                'name': display.name,
                'access_token': display.access_token,
            },
            'prep_display_id': display.id,
            'pos_config_id': display._get_pos_config_ids()[:1].id or False,
            'nomenclature_id': False,
        }
        theme = request.httprequest.cookies.get('prep_theme', 'light')
        return request.render('pos_enterprise.prep_display_index', {
            'display': display,
            'access_token': display.access_token,
            'session_info_json': session_info,
            'theme': theme,
            'debug': request.session.debug,
        })

    @http.route('/pos_preparation_display/change_theme', auth='user', type='jsonrpc')
    def change_theme(self, theme=None, **kwargs):
        return True
