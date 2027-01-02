# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    planning_rental_slot_count = fields.Integer(
        string='Rental Shifts',
        compute='_compute_planning_rental_slot_count',
    )

    def _compute_planning_rental_slot_count(self):
        Slot = self.env['planning.slot']
        for order in self:
            order.planning_rental_slot_count = Slot.search_count(
                [('rental_order_id', '=', order.id)]
            )

    def action_view_rental_planning(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rental Planning'),
            'res_model': 'planning.slot',
            'view_mode': 'gantt,calendar,list,form',
            'domain': [('rental_order_id', '=', self.id)],
            'context': {'from_rental_order': self.id, 'default_rental_order_id': self.id},
            'target': 'current',
        }

    def _prepare_rental_shift_vals(self):
        """Values for a Planning shift covering a rental order's period.

        The shift mirrors the rental window (start/end and allocated hours)
        and links back to the order so planners can see the customer and the
        rented product. Resource assignment is left to the planner.
        """
        self.ensure_one()
        hours = 0.0
        if self.rental_start_date and self.rental_return_date:
            delta = self.rental_return_date - self.rental_start_date
            hours = delta.total_seconds() / 3600.0
        return {
            'name': _('Rental: %s', self.name),
            'start_datetime': self.rental_start_date,
            'end_datetime': self.rental_return_date,
            'allocated_hours': hours,
            'rental_order_id': self.id,
            'company_id': self.company_id.id if self.company_id else False,
        }

    def action_create_rental_shift(self):
        self.ensure_one()
        if not self.is_rental_order:
            raise UserError(_('Only rental orders with a rental period can be planned.'))
        slot = self.env['planning.slot'].sudo().create(self._prepare_rental_shift_vals())
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'planning.slot',
            'res_id': slot.id,
            'view_mode': 'form',
            'target': 'current',
        }
