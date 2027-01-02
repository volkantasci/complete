# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class PlanningSlot(models.Model):
    _inherit = 'planning.slot'

    rental_order_id = fields.Many2one(
        'sale.order',
        string='Rental Order',
        index=True,
        ondelete='cascade',
        help='Online rental order this shift prepares.',
    )
