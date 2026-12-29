# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

COST_TYPE_SELECTION = [
    ('energy', 'Energy'),
    ('depreciation', 'Depreciation'),
    ('tooling', 'Tooling'),
    ('maintenance', 'Maintenance'),
    ('labor', 'Labor'),
    ('overhead', 'Overhead'),
    ('other', 'Other'),
]


class WorkcenterCostComponent(models.Model):
    _name = 'complete.workcenter.cost.component'
    _description = 'Workcenter Cost Component'
    _order = 'sequence, id'

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        required=True,
        ondelete='cascade',
        index=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Component', required=True)
    cost_type = fields.Selection(
        COST_TYPE_SELECTION,
        string='Cost Type',
        required=True,
        default='energy',
    )
    cost_basis = fields.Selection(
        [('hourly', 'Per Hour'), ('monthly', 'Per Month')],
        string='Cost Basis',
        required=True,
        default='hourly',
    )
    amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
        default=0.0,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='workcenter_id.company_id.currency_id',
        store=True,
        readonly=True,
    )
    hourly_cost = fields.Float(
        string='Hourly Rate',
        compute='_compute_hourly_cost',
        store=True,
        help='Hourly amount for an hourly component; a monthly amount divided by the '
        'work center planned monthly hours for a monthly component.',
    )
    active = fields.Boolean(string='Active', default=True)

    @api.depends('amount', 'cost_basis', 'workcenter_id.monthly_planned_hours')
    def _compute_hourly_cost(self):
        for component in self:
            if component.cost_basis == 'monthly':
                planned_hours = component.workcenter_id.monthly_planned_hours
                component.hourly_cost = (
                    component.amount / planned_hours if planned_hours > 0 else 0.0
                )
            else:
                component.hourly_cost = component.amount

    @api.model_create_multi
    def create(self, vals_list):
        first_workcenters = self.env['mrp.workcenter']
        for vals in vals_list:
            workcenter_id = vals.get('workcenter_id')
            if type(workcenter_id) is not int:
                continue
            workcenter = self.env['mrp.workcenter'].browse(workcenter_id)
            if (
                workcenter
                and not workcenter.cost_component_ids
                and workcenter not in first_workcenters
            ):
                first_workcenters |= workcenter
        for workcenter in first_workcenters:
            # Remember the manual rate so that removing every component restores it.
            workcenter.with_context(wc_costing_sync=True).write(
                {'manual_costs_hour': workcenter.costs_hour}
            )
        components = super().create(vals_list)
        components.mapped('workcenter_id')._wc_costing_sync()
        return components

    def write(self, vals):
        workcenters = self.mapped('workcenter_id')
        result = super().write(vals)
        (workcenters | self.mapped('workcenter_id'))._wc_costing_sync()
        return result

    def unlink(self):
        workcenters = self.mapped('workcenter_id')
        result = super().unlink()
        workcenters.exists()._wc_costing_sync()
        return result