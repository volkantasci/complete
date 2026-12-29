# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.sql import table_exists


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    monthly_planned_hours = fields.Float(
        string='Monthly Planned Hours',
        default=176.0,
        help='Planned monthly hours used to convert monthly fixed costs to hourly rates.',
    )
    cost_component_ids = fields.One2many(
        'complete.workcenter.cost.component',
        'workcenter_id',
        string='Cost Components',
    )
    manual_costs_hour = fields.Float(
        string='Manual Cost per Hour',
        copy=False,
        help='Manual hourly cost preserved while cost components drive the standard hourly cost.',
    )
    component_costs_hour = fields.Float(
        string='Component Cost per Hour',
        compute='_compute_component_costs_hour',
        compute_sudo=True,
        help='Sum of the hourly rates of the active cost components.',
    )
    effective_hourly_cost = fields.Float(
        string='Hourly Cost',
        compute='_compute_effective_hourly_cost',
        compute_sudo=True,
        help='Component hourly total when the work center has active cost components, '
        'else the standard cost per hour.',
    )
    has_cost_components = fields.Boolean(
        string='Has Cost Components',
        compute='_compute_has_cost_components',
        compute_sudo=True,
    )
    open_workorder_count = fields.Integer(
        string='Open Work Orders',
        compute='_compute_live_cost',
        search='_search_open_workorder_count',
        compute_sudo=True,
    )
    live_hours = fields.Float(
        string='Live Hours',
        compute='_compute_live_cost',
        compute_sudo=True,
    )
    live_cost = fields.Monetary(
        string='Live Cost',
        currency_field='currency_id',
        compute='_compute_live_cost',
        compute_sudo=True,
    )

    @api.depends(
        'cost_component_ids.hourly_cost',
        'cost_component_ids.active',
        'cost_component_ids.cost_type',
    )
    def _compute_component_costs_hour(self):
        for workcenter in self:
            active = workcenter.cost_component_ids.filtered('active')
            workcenter.component_costs_hour = sum(active.mapped('hourly_cost'))

    @api.depends('cost_component_ids.active')
    def _compute_has_cost_components(self):
        for workcenter in self:
            workcenter.has_cost_components = bool(
                workcenter.cost_component_ids.filtered('active')
            )

    @api.depends(
        'component_costs_hour',
        'costs_hour',
        'cost_component_ids.active',
    )
    def _compute_effective_hourly_cost(self):
        for workcenter in self:
            active = workcenter.cost_component_ids.filtered('active')
            workcenter.effective_hourly_cost = (
                workcenter.component_costs_hour if active else workcenter.costs_hour
            )

    @api.model
    def _search_open_workorder_count(self, operator, value):
        workorders = self.env['mrp.workorder'].sudo()._search([
            ('state', 'not in', ('done', 'cancel')),
        ])
        self.env.cr.execute(
            'SELECT DISTINCT workcenter_id FROM mrp_workorder WHERE id IN %s',
            [tuple(workorders) or (0,)],
        )
        ids = [row[0] for row in self.env.cr.fetchall() if row[0]]
        workcenter_ids = self.sudo()._search([('id', 'in', ids)])
        if operator in ('>', '>=', '!=', '<>'):
            workcenter_ids = self.sudo()._search([('id', 'not in', ids)])
        return [('id', 'in', workcenter_ids)]

    @api.model
    def _wc_costing_now(self):
        value = self.env.context.get('wc_costing_now')
        if not value:
            return fields.Datetime.now()
        if isinstance(value, str):
            return fields.Datetime.to_datetime(value)
        return value

    def _wc_costing_sync(self):
        for workcenter in self:
            active = workcenter.cost_component_ids.filtered('active')
            target = (
                workcenter.component_costs_hour
                if active
                else workcenter.manual_costs_hour
            )
            if workcenter.costs_hour != target:
                workcenter.with_context(wc_costing_sync=True).write({'costs_hour': target})

    def init(self):
        super().init()
        cr = self.env.cr
        if table_exists(cr, 'complete_workcenter_cost_component'):
            cr.execute("""
                UPDATE mrp_workcenter wc
                SET manual_costs_hour = wc.costs_hour
                WHERE COALESCE(wc.manual_costs_hour, 0) = 0
                  AND COALESCE(wc.costs_hour, 0) <> 0
                  AND NOT EXISTS (
                      SELECT 1 FROM complete_workcenter_cost_component c
                      WHERE c.workcenter_id = wc.id
                  )
            """)
        else:
            cr.execute("""
                UPDATE mrp_workcenter
                SET manual_costs_hour = costs_hour
                WHERE COALESCE(manual_costs_hour, 0) = 0
                  AND COALESCE(costs_hour, 0) <> 0
            """)

    @api.depends(
        'order_ids.state',
        'order_ids.time_ids.date_start',
        'order_ids.time_ids.date_end',
        'costs_hour',
        'component_costs_hour',
        'cost_component_ids.active',
        'cost_component_ids.hourly_cost',
    )
    @api.depends_context('wc_costing_now')
    def _compute_live_cost(self):
        now = self._wc_costing_now()
        open_workorders = self.env['mrp.workorder'].sudo().search([
            ('workcenter_id', 'in', self.ids),
            ('state', 'not in', ('done', 'cancel')),
        ])
        for workcenter in self:
            workorders = open_workorders.filtered(
                lambda wo, wc=workcenter: wo.workcenter_id.id == wc.id
            )
            live_hours = 0.0
            for workorder in workorders:
                intervals = []
                for log in workorder.time_ids.sudo():
                    start = log.date_start
                    if not start:
                        continue
                    end = log.date_end or now
                    if end > start:
                        intervals.append((start, end))
                # Merge overlapping log intervals so parallel timers count once.
                merged = []
                for start, end in sorted(intervals):
                    if merged and start <= merged[-1][1]:
                        merged[-1] = (merged[-1][0], max(merged[-1][1], end))
                    else:
                        merged.append((start, end))
                live_hours += sum(
                    (end - start).total_seconds() / 3600.0
                    for start, end in merged
                )
            active = workcenter.cost_component_ids.filtered('active')
            rate = workcenter.component_costs_hour if active else workcenter.costs_hour
            workcenter.open_workorder_count = len(workorders)
            workcenter.live_hours = live_hours
            workcenter.live_cost = live_hours * rate

    @api.constrains('monthly_planned_hours')
    def _check_monthly_planned_hours(self):
        for workcenter in self:
            if workcenter.monthly_planned_hours < 0:
                raise ValidationError(
                    _('Monthly planned hours cannot be negative.')
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'costs_hour' in vals and 'manual_costs_hour' not in vals:
                vals['manual_costs_hour'] = vals['costs_hour']
        records = super().create(vals_list)
        records._wc_costing_sync()
        return records

    def write(self, vals):
        vals = dict(vals)
        syncing = self.env.context.get('wc_costing_sync')
        if 'costs_hour' in vals and not syncing:
            vals.setdefault('manual_costs_hour', vals['costs_hour'])
        result = super().write(vals)
        if not syncing and (
            {'costs_hour', 'manual_costs_hour', 'monthly_planned_hours', 'cost_component_ids'}
            & set(vals)
        ):
            self._wc_costing_sync()
        return result