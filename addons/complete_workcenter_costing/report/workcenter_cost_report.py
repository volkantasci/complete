# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.models import TableSQL
from odoo.tools import SQL

COST_TYPES = (
    'energy',
    'depreciation',
    'tooling',
    'maintenance',
    'labor',
    'overhead',
    'other',
)


class WorkcenterCostReport(models.Model):
    _name = 'complete.workcenter.cost.report'
    _description = 'Workcenter Cost Analysis Report'
    _auto = False
    _rec_name = 'workorder_id'
    _order = 'date desc, id desc'

    workorder_id = fields.Many2one(
        'mrp.workorder', string='Work Order', readonly=True
    )
    production_id = fields.Many2one(
        'mrp.production', string='Manufacturing Order', readonly=True
    )
    workcenter_id = fields.Many2one(
        'mrp.workcenter', string='Work Center', readonly=True
    )
    operation_id = fields.Many2one(
        'mrp.routing.workcenter', string='Operation', readonly=True
    )
    operation_name = fields.Char(string='Operation Name', readonly=True)
    product_id = fields.Many2one(
        'product.product', string='Product', readonly=True
    )
    date = fields.Datetime(string='Date', readonly=True)
    state = fields.Selection(
        [
            ('blocked', 'Blocked'),
            ('ready', 'To Do'),
            ('progress', 'In Progress'),
            ('done', 'Done'),
        ],
        string='Status',
        readonly=True,
    )
    qty_produced = fields.Float(
        string='Quantity Produced', readonly=True
    )
    hours = fields.Float(
        string='Hours', readonly=True, groups='mrp.group_mrp_routings'
    )
    energy_cost = fields.Monetary(
        string='Energy Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    depreciation_cost = fields.Monetary(
        string='Depreciation Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    tooling_cost = fields.Monetary(
        string='Tooling Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    maintenance_cost = fields.Monetary(
        string='Maintenance Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    labor_cost = fields.Monetary(
        string='Labor Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    overhead_cost = fields.Monetary(
        string='Overhead Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    other_cost = fields.Monetary(
        string='Other Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    total_cost = fields.Monetary(
        string='Total Cost', readonly=True, groups='mrp.group_mrp_routings'
    )
    hourly_rate = fields.Monetary(
        string='Hourly Rate',
        readonly=True,
        groups='mrp.group_mrp_routings',
        aggregator='avg',
    )
    unit_cost = fields.Monetary(
        string='Unit Cost',
        readonly=True,
        groups='mrp.group_mrp_routings',
        aggregator='avg',
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', readonly=True, required=True
    )
    company_id = fields.Many2one(
        'res.company', string='Company', readonly=True
    )

    @property
    def _table_sql(self) -> SQL:
        # Correlated subqueries bypass ORM flush bookkeeping, hence flush first.
        self.env.flush_all()
        query = self.env['mrp.workorder'].sudo()._search([
            ('state', '!=', 'cancel'),
        ])
        table = query.table
        columns = [
            SQL('%s AS %s', self._select_dict(table).get(fname, SQL('NULL')), SQL.identifier(fname))
            for fname, field in self._fields.items()
            if field.store
        ]
        return query.subselect(*columns)

    def _select_dict(self, table: TableSQL):
        wo = SQL.identifier(table._alias)
        workcenter = SQL('%s.workcenter_id', wo)
        production = SQL('%s.production_id', wo)
        mp = SQL('mrp_production mp WHERE mp.id = %s', production)
        component_filter = SQL('c.workcenter_id = %s AND c.active', workcenter)
        component_count = SQL(
            '(SELECT COUNT(*) FROM complete_workcenter_cost_component c '
            'WHERE %s)',
            component_filter,
        )
        component_sum = SQL(
            '(SELECT COALESCE(SUM(c.hourly_cost), 0.0) '
            'FROM complete_workcenter_cost_component c WHERE %s)',
            component_filter,
        )
        workcenter_rate = SQL(
            '(SELECT COALESCE(w.costs_hour, 0.0) FROM mrp_workcenter w '
            'WHERE w.id = %s)',
            workcenter,
        )
        # Production Analysis rate preference: the work order's own rate, then
        # the work center's standard rate.
        standard_rate = SQL(
            'COALESCE(NULLIF(%s.costs_hour, 0.0), %s, 0.0)',
            wo,
            workcenter_rate,
        )
        has_components = SQL('(%s > 0)', component_count)
        hourly_rate = SQL(
            'CASE WHEN %s THEN (%s) ELSE %s END',
            has_components,
            component_sum,
            standard_rate,
        )
        # Same duration semantics as Production Analysis (mrp.report): the stored
        # work order duration, or the expected duration in estimated cost mode.
        duration = SQL(
            "CASE WHEN %s.cost_mode = 'estimated' "
            'AND COALESCE(%s.duration_expected, 0.0) <> 0.0 '
            'THEN %s.duration_expected ELSE COALESCE(%s.duration, 0.0) END',
            wo,
            wo,
            wo,
            wo,
        )
        hours = SQL('(%s) / 60.0', duration)

        def type_cost(cost_type):
            else_value = standard_rate if cost_type == 'other' else SQL('0.0')
            type_sum = SQL(
                '(SELECT COALESCE(SUM(c.hourly_cost), 0.0) '
                'FROM complete_workcenter_cost_component c '
                'WHERE c.workcenter_id = %s AND c.active AND c.cost_type = %s)',
                workcenter,
                cost_type,
            )
            return SQL(
                '(%s) * CASE WHEN %s THEN %s ELSE %s END',
                hours,
                has_components,
                type_sum,
                else_value,
            )

        total_cost = SQL('(%s) * (%s)', hours, hourly_rate)
        return {
            'id': SQL('%s.id', wo),
            'workorder_id': SQL('%s.id', wo),
            'production_id': production,
            'workcenter_id': workcenter,
            'operation_id': SQL('%s.operation_id', wo),
            'operation_name': SQL(
                'COALESCE((SELECT ro.name FROM mrp_routing_workcenter ro '
                'WHERE ro.id = %s.operation_id), %s.name)',
                wo,
                wo,
            ),
            'product_id': SQL('(SELECT mp.product_id FROM %s)', mp),
            'date': SQL(
                'COALESCE(%s.date_start, (SELECT mp.date_start FROM %s), '
                '%s.date_finished, (SELECT mp.date_finished FROM %s))',
                wo,
                mp,
                wo,
                mp,
            ),
            'state': SQL('%s.state', wo),
            'qty_produced': SQL('%s.qty_produced', wo),
            'hours': hours,
            'energy_cost': type_cost('energy'),
            'depreciation_cost': type_cost('depreciation'),
            'tooling_cost': type_cost('tooling'),
            'maintenance_cost': type_cost('maintenance'),
            'labor_cost': type_cost('labor'),
            'overhead_cost': type_cost('overhead'),
            'other_cost': type_cost('other'),
            'total_cost': total_cost,
            'hourly_rate': hourly_rate,
            'unit_cost': SQL(
                'CASE WHEN %s.qty_produced <> 0.0 '
                'THEN (%s) / %s.qty_produced ELSE 0.0 END',
                wo,
                total_cost,
                wo,
            ),
            'currency_id': SQL(
                '(SELECT rc.currency_id FROM res_company rc '
                'WHERE rc.id = (SELECT mp.company_id FROM %s))',
                mp,
            ),
            'company_id': SQL('(SELECT mp.company_id FROM %s)', mp),
        }

    def _read_group_select(self, table: TableSQL, aggregate_spec: str) -> SQL:
        fname, _, func = aggregate_spec.partition(':')
        if fname == 'unit_cost' and func == 'avg':
            return SQL(
                'COALESCE(SUM(%s * %s) / NULLIF(SUM(%s), 0.0), 0.0)',
                table.unit_cost,
                table.qty_produced,
                table.qty_produced,
            )
        return super()._read_group_select(table, aggregate_spec)