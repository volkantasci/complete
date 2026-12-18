# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.addons.pos_self_order.controllers.orders import PosSelfOrderController  # pdis-bridge
from odoo.exceptions import UserError  # pdis-bridge
from odoo.http import request  # pdis-bridge
from odoo.tools import consteq  # pdis-bridge


class PosSelfOrderPreparationDisplayController(PosSelfOrderController):  # pos-sopd
    @http.route(
        '/pos-self-order/change-printer-status', auth='public', type='jsonrpc', website=True
    )
    def change_printer_status(self, access_token, has_paper):  # pdis-bridge
        pos_config = self._verify_pos_config(access_token)  # pdis-bridge
        if bool(has_paper) != bool(pos_config.has_paper):  # pdis-bridge
            pos_config.write({'has_paper': bool(has_paper)})  # pdis-bridge
        request.env['pos.prep.display'].sudo()._paper_status_change(pos_config)  # pdis-bridge
        return True

    @http.route('/pos-self-order/remove-order', auth='public', type='jsonrpc', website=True)
    def remove_order(self, access_token, order_id, order_access_token):  # pdis-bridge
        pos_config = self._verify_pos_config(access_token)  # pdis-bridge
        pos_order = pos_config.env['pos.order'].browse(order_id)  # pdis-bridge
        blocked = (
            pos_order.exists()
            and consteq(pos_order.access_token, order_access_token)  # pdis-bridge
            and pos_order.state == 'draft'  # pdis-bridge
            and not pos_order.can_be_cancelled()  # pdis-bridge
        )
        if blocked:
            message = _(
                'This order has already been sent to the kitchen. '  # pdis-bridge
                'It can no longer be cancelled online.'  # pdis-bridge
            )
            raise UserError(message)
        return super().remove_order(access_token, order_id, order_access_token)  # pdis-bridge
