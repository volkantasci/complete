# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.addons.pos_self_order.controllers.orders import PosSelfOrderController
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import consteq


class PosSelfOrderPreparationDisplayController(PosSelfOrderController):  # pos-sopd
    @http.route(
        '/pos-self-order/change-printer-status', auth='public', type='jsonrpc', website=True
    )
    def change_printer_status(self, access_token, has_paper):
        pos_config = self._verify_pos_config(access_token)
        if bool(has_paper) != bool(pos_config.has_paper):
            pos_config.write({'has_paper': bool(has_paper)})
        request.env['pos.prep.display'].sudo()._paper_status_change(pos_config)
        return True

    @http.route('/pos-self-order/remove-order', auth='public', type='jsonrpc', website=True)
    def remove_order(self, access_token, order_id, order_access_token):
        pos_config = self._verify_pos_config(access_token)
        pos_order = pos_config.env['pos.order'].browse(order_id)
        blocked = (
            pos_order.exists()
            and consteq(pos_order.access_token, order_access_token)
            and pos_order.state == 'draft'
            and not pos_order.can_be_cancelled()
        )
        if blocked:
            message = _(
                'This order has already been sent to the kitchen. '
                'It can no longer be cancelled online.'
            )
            raise UserError(message)
        return super().remove_order(access_token, order_id, order_access_token)
