# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.models import TableSQL
from odoo.tools import SQL


class ProductionCostReport(models.Model):  # costing SQL source
    _name = 'mrp.report'
    _description = 'Production Analysis Report'
    _auto = False
    _rec_name = 'production_id'
    _order = 'date_finished desc'

    # Linked MO and company columns
    production_id = (
        fields.Many2one(
            'mrp.production',
            string='Manufacturing Order',
            readonly=True,
        )
    )
    company_id = (
        fields.Many2one('res.company', string='Company', readonly=True)
    )
    currency_id = (
        fields.Many2one(
            'res.currency',
            string='Currency',
            readonly=True,
            required=True,
        )
    )
    date_finished = (
        fields.Datetime(string='End Date', readonly=True)
    )
    product_id = (
        fields.Many2one('product.product', string='Product', readonly=True)
    )

    # Output quantities and yield
    qty_produced = (
        fields.Float(
            string='Quantity Produced',
            readonly=True,
            help='Finished units booked as produced on the MO.',
        )
    )
    qty_demanded = (
        fields.Float(
            string='Quantity Demanded',
            readonly=True,
        )
    )
    yield_rate = (
        fields.Float(
            string='Yield Rate (%)',
            readonly=True,
            aggregator='avg',
        )
    )

    # Cost totals
    component_cost = (
        fields.Monetary(
            string='Total Component Cost',
            readonly=True,
            help='Raw material cost consumed by the MO.',
        )
    )
    workcenter_cost = (
        fields.Monetary(
            string='Total Work Center Cost',
            readonly=True,
            groups='mrp.group_mrp_routings',
            help='Cost of work center operations.',
        )
    )
    extra_cost = (
        fields.Monetary(
            string='Extra Cost',
            readonly=True,
        )
    )
    total_cost = (
        fields.Monetary(
            string='Total Cost',
            readonly=True,
            help='Whole manufacturing cost of the MO.',
        )
    )
    duration = (
        fields.Float(
            string='Duration',
            readonly=True,
            groups='mrp.group_mrp_routings',
        )
    )

    # Per-unit averages computed during read_group
    unit_cost = (
        fields.Monetary(
            string='Total Cost / Unit',
            readonly=True,
            aggregator='avg',
            help='Total manufacturing cost per produced unit.',
        )
    )
    unit_component_cost = (
        fields.Monetary(
            string='Total Component Cost / Unit',
            readonly=True,
            aggregator='avg',
            help='Component cost per produced unit.',
        )
    )
    unit_workcenter_cost = (
        fields.Monetary(
            string='Total Work Center Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
            help='Work center cost per produced unit.',
        )
    )
    unit_duration = (
        fields.Float(
            string='Duration / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
        )
    )
    byproduct_cost = (
        fields.Monetary(
            string='By-Products Total Cost',
            readonly=True,
            groups='mrp.group_mrp_byproducts',
        )
    )

    # Expected values filled in by the work-order bridge
    expected_component_cost_unit = (
        fields.Monetary(
            string='Expected Component Cost / Unit',
            readonly=True,
            aggregator='avg',
        )
    )
    expected_employee_cost_unit = (
        fields.Monetary(
            string='Expected Employee Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
        )
    )
    expected_workcenter_cost_unit = (
        fields.Monetary(
            string='Expected Work Center Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
        )
    )
    expected_total_cost_unit = (
        fields.Monetary(
            string='Expected Total Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
        )
    )

    @property
    def _table_sql(
        self,
    ) -> SQL:
        # Correlated subqueries bypass ORM flush bookkeeping, hence flush first.
        self.env.flush_all()
        production = self.env['mrp.production'].sudo()
        found = production._search([('state', '=', 'done')])
        table = found.table
        columns = self._select_dict_to_list(self._select_dict(table))
        return found.subselect(*columns)

    def _select_dict_to_list(
        self, select_dict
    ):
        columns = []
        for fname, field in self._fields.items():
            if not field.store:
                continue
            value = select_dict.get(fname, SQL('NULL'))
            columns.append(
                SQL('%s AS %s', value, SQL.identifier(fname))
            )
        return columns

    def _qty_produced_sql(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        sm.quantity
                        * COALESCE(mu.factor, 1.0)
                        / NULLIF(
                            COALESCE(pu.factor, 1.0),
                            0.0
                        )
                    ),
                    0.0
                )
                FROM stock_move sm
                JOIN stock_location sl
                    ON (
                        sl.id = sm.location_dest_id
                    )
                LEFT JOIN uom_uom mu
                    ON (
                        mu.id = sm.uom_id
                    )
                JOIN product_product pp
                    ON (
                        pp.id = sm.product_id
                    )
                JOIN product_template pt
                    ON (
                        pt.id = pp.product_tmpl_id
                    )
                LEFT JOIN uom_uom pu
                    ON (
                        pu.id = pt.uom_id
                    )
                WHERE sm.production_id = %s
                  AND sm.product_id = %s
                  AND sm.state = 'done'
                  AND sl.usage != 'inventory'
            )""",
            table.id,
            table.product_id,
        )

    def _qty_demanded_sql(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        sm.product_uom_qty
                        * COALESCE(mu.factor, 1.0)
                        / NULLIF(
                            COALESCE(pu.factor, 1.0),
                            0.0
                        )
                    ),
                    0.0
                )
                FROM stock_move sm
                JOIN stock_location sl
                    ON (
                        sl.id = sm.location_dest_id
                    )
                LEFT JOIN uom_uom mu
                    ON (
                        mu.id = sm.uom_id
                    )
                JOIN product_product pp
                    ON (
                        pp.id = sm.product_id
                    )
                JOIN product_template pt
                    ON (
                        pt.id = pp.product_tmpl_id
                    )
                LEFT JOIN uom_uom pu
                    ON (
                        pu.id = pt.uom_id
                    )
                WHERE sm.production_id = %s
                  AND sm.product_id = %s
                  AND sm.state = 'done'
                  AND sl.usage != 'inventory'
            )""",
            table.id,
            table.product_id,
        )

    def _component_cost_raw(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        -COALESCE(sm.value, 0.0)
                    ),
                    0.0
                )
                FROM stock_move sm
                JOIN stock_location sl
                    ON (
                        sl.id = sm.location_dest_id
                    )
                WHERE (sm.raw_material_production_id = %s)
                  AND sm.state = 'done'
                  AND sl.usage != 'inventory'
            )""",
            table.id,
        )

    def _workcenter_duration_raw(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(wo.duration),
                    0.0
                )
                FROM mrp_workorder wo
                WHERE wo.production_id = %s
                  AND wo.state != 'cancel'
            )""",
            table.id,
        )

    def _workcenter_cost_raw(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        (
                            CASE
                                WHEN (wo.cost_mode = 'estimated')
                                THEN COALESCE(
                                    wo.duration_expected, 0.0
                                )
                                ELSE (
                                    SELECT COALESCE(
                                        SUM(t.duration),
                                        0.0
                                    )
                                    FROM
                                        mrp_workcenter_productivity t
                                    WHERE t.workorder_id = wo.id
                                )
                            END
                        )
                        * COALESCE(
                            NULLIF(wo.costs_hour, 0.0),
                            wc.costs_hour,
                            0.0
                        )
                        / 60.0
                    ),
                    0.0
                )
                FROM mrp_workorder wo
                JOIN mrp_workcenter wc
                    ON (
                        wc.id = wo.workcenter_id
                    )
                WHERE wo.production_id = %s
                  AND wo.state != 'cancel'
            )""",
            table.id,
        )

    def _extra_cost_raw(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            'COALESCE(%s, 0.0) * COALESCE(%s, 0.0)',
            SQL(
                '%s.extra_cost',
                SQL.identifier(table._alias),
            ),
            SQL(
                '%s.product_qty',
                SQL.identifier(table._alias),
            ),
        )

    def _total_cost(
        self, table: TableSQL
    ) -> SQL:
        component_sql = self._component_cost_raw(table)
        workcenter_sql = self._workcenter_cost_raw(table)
        extra_sql = self._extra_cost_raw(table)
        return SQL('(%s + %s + %s)', component_sql, workcenter_sql, extra_sql)

    def _byproduct_factor(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(1.0 - COALESCE(
                (
                    SELECT SUM(sm.cost_share)
                    FROM stock_move sm
                    WHERE sm.production_id = %s
                      AND sm.state = 'done'
                ),
                0.0
            ) / 100.0)""",
            table.id,
        )

    def _unit_cost_expr(
        self, table: TableSQL, raw_cost: SQL
    ) -> SQL:
        produced = self._qty_produced_sql(table)
        byproduct = self._byproduct_factor(table)
        consolidation = table.consolidation_rate
        return SQL(
            'COALESCE((%s) * (%s) / NULLIF(%s, 0.0) * %s, 0.0)',
            raw_cost,
            byproduct,
            produced,
            consolidation,
        )

    def _select_dict(
        self, table: TableSQL
    ):
        rate = SQL('COALESCE(%s, 1.0)', table.consolidation_rate)
        component_cost_raw = self._component_cost_raw(table)
        workcenter_cost_raw = self._workcenter_cost_raw(table)
        extra_cost_raw = self._extra_cost_raw(table)
        total_cost_raw = self._total_cost(table)
        produced = self._qty_produced_sql(table)
        demanded = self._qty_demanded_sql(table)
        duration_raw = self._workcenter_duration_raw(table)
        return {
            'id': table.id,
            'production_id': table.id,
            'company_id': table.company_id,
            'currency_id': table.company_id.currency_id,
            'date_finished': table.date_finished,
            'product_id': table.product_id,
            'qty_produced': produced,
            'qty_demanded': demanded,
            'yield_rate': SQL(
                'COALESCE(%s / NULLIF(%s, 0.0) * 100.0, 0.0)',
                produced,
                demanded,
            ),
            'component_cost': SQL('(%s) * %s', component_cost_raw, rate),
            'workcenter_cost': SQL('(%s) * %s', workcenter_cost_raw, rate),
            'extra_cost': SQL('(%s) * %s', extra_cost_raw, rate),
            'total_cost': SQL('(%s) * %s', total_cost_raw, rate),
            'duration': duration_raw,
            'unit_cost': self._unit_cost_expr(table, total_cost_raw),
            'unit_component_cost': self._unit_cost_expr(
                table, component_cost_raw
            ),
            'unit_workcenter_cost': self._unit_cost_expr(
                table, workcenter_cost_raw
            ),
            'unit_duration': SQL(
                'COALESCE(%s / NULLIF(%s, 0.0), 0.0)',
                duration_raw,
                produced,
            ),
            'byproduct_cost': SQL(
                'COALESCE((%s) * %s / NULLIF(%s, 0.0), 0.0)',
                total_cost_raw,
                rate,
                produced,
            ),
            'expected_component_cost_unit': SQL('NULL::numeric'),
            'expected_employee_cost_unit': SQL('NULL::numeric'),
            'expected_workcenter_cost_unit': SQL('NULL::numeric'),
            'expected_total_cost_unit': SQL('NULL::numeric'),
        }

    def _read_group_select(
        self, table: TableSQL, aggregate_spec: str
    ) -> SQL:
        fname, _, func = aggregate_spec.partition(':')
        if fname == 'yield_rate' and func == 'avg':
            return SQL(
                'COALESCE(SUM(%s) / NULLIF(SUM(%s), 0.0) * 100.0, 0.0)',
                table.qty_produced,
                table.qty_demanded,
            )
        unit_avgs = (
            'unit_cost',
            'unit_component_cost',
            'unit_workcenter_cost',
            'unit_duration',
        )
        if fname in unit_avgs and func == 'avg':
            return SQL(
                'COALESCE(SUM(%s * %s) / NULLIF(SUM(%s), 0.0), 0.0)',
                table[fname],
                table.qty_produced,
                table.qty_produced,
            )
        parent = super()
        return parent._read_group_select(table, aggregate_spec)