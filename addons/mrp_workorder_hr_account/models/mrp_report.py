# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import namedtuple

from odoo import fields, models
from odoo.models import TableSQL
from odoo.tools import SQL

OpCost = namedtuple('OpCost', ['total_emp'])


class LaborCostReport(models.Model):
    _inherit = 'mrp.report'

    employee_cost = (
        fields.Monetary(
            string='Total Employee Cost',
            readonly=True,
            groups='mrp.group_mrp_routings',
            help='Employee labor cost logged on work orders.',
        )
    )
    unit_employee_cost = (
        fields.Monetary(
            string='Total Employee Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
            help='Employee labor cost per produced unit.',
        )
    )
    operation_cost = (
        fields.Monetary(
            string='Total Operation Cost',
            readonly=True,
            groups='mrp.group_mrp_routings',
            help='Work center plus employee cost of operations.',
        )
    )
    unit_operation_cost = (
        fields.Monetary(
            string='Total Operation Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
            help='Operation cost per produced unit.',
        )
    )
    expected_operation_cost_unit = (
        fields.Monetary(
            string='Expected Operation Cost / Unit',
            readonly=True,
            aggregator='avg',
            groups='mrp.group_mrp_routings',
        )
    )

    def _get_op_cost(
        self, table: TableSQL
    ) -> OpCost:
        total_emp = SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        CASE
                            WHEN (wo.cost_mode = 'estimated')
                            THEN COALESCE(
                                wo.duration_expected,
                                0.0
                            ) / 60.0
                            * COALESCE(
                                wo.employee_costs_hour,
                                0.0
                            )
                            ELSE (
                                SELECT COALESCE(
                                    SUM(
                                        t.duration / 60.0
                                        * t.employee_cost
                                    ),
                                    0.0
                                )
                                FROM
                                    mrp_workcenter_productivity t
                                WHERE t.workorder_id = wo.id
                            )
                        END
                    ),
                    0.0
                )
                FROM mrp_workorder wo
                WHERE wo.production_id = %s
                  AND wo.state != 'cancel'
            )""",
            table.id,
        )
        return OpCost(total_emp=total_emp)  # labor total

    def _total_cost(
        self, table: TableSQL
    ) -> SQL:
        base_cost = super()._total_cost(table)
        employee_cost = self._get_op_cost(table)
        return SQL('(%s + %s)', base_cost, employee_cost.total_emp)

    def _expected_component_cost_unit(
        self, table: TableSQL
    ) -> SQL:
        return SQL(
            """(
                SELECT COALESCE(
                    SUM(
                        COALESCE(
                            (
                                blp.standard_price
                                ->> (%s::text)
                            )::double precision,
                            0.0
                        )
                        * COALESCE(
                            bl.product_qty, 0.0
                        )
                        / NULLIF(
                            COALESCE(b.product_qty, 0.0),
                            0.0
                        )
                    ),
                    0.0
                )
                FROM mrp_bom_line bl
                JOIN mrp_bom b
                    ON (
                        b.id = bl.bom_id
                    )
                JOIN product_product blp
                    ON (
                        blp.id = bl.product_id
                    )
                WHERE bl.bom_id = %s
            )""",
            table.company_id,
            table.bom_id,
        )

    def _expected_operation_costs(
        self, table: TableSQL
    ):
        base_sql = """(
            SELECT COALESCE(
                SUM(
                    (
                        COALESCE(
                            c.setup,
                            wc.time_start,
                            0.0
                        )
                        + COALESCE(
                            c.cleanup, wc.time_stop, 0.0
                        )
                        + CEIL(
                            %(target_qty)s
                            / NULLIF(
                                COALESCE(c.cap_qty, 1.0),
                                0.0
                            )
                        ) * (
                            CASE
                                WHEN (op.time_mode = 'manual')
                                THEN COALESCE(
                                    op.time_cycle_manual,
                                    0.0
                                )
                                ELSE COALESCE(
                                    (
                                        SELECT
                                            SUM(h.duration)
                                            / NULLIF(
                                                SUM(
                                                    CEIL(
                                                        h.qty_produced
                                                        / NULLIF(
                                                            COALESCE(
                                                                c.cap_qty,
                                                                1.0
                                                            ),
                                                            0.0
                                                        )
                                                    )
                                                ),
                                                0.0
                                            )
                                        FROM (
                                            SELECT
                                                w.duration,
                                                w.qty_produced
                                            FROM mrp_workorder w
                                            WHERE w.operation_id = op.id
                                              AND w.state = 'done'
                                              AND w.qty_produced > 0
                                            ORDER BY
                                                w.date_finished DESC,
                                                w.id DESC
                                            LIMIT GREATEST(
                                                COALESCE(
                                                    op.time_mode_batch,
                                                    10
                                                ),
                                                1
                                            )
                                        ) h
                                    ),
                                    op.time_cycle_manual,
                                    0.0
                                )
                            END
                        )
                        * 100.0
                        / COALESCE(
                            NULLIF(wc.time_efficiency, 0.0),
                            100.0
                        )
                    )
                    / NULLIF(%(target_qty)s, 0.0)
                    / 60.0
                    * COALESCE(%(rate_col)s, 0.0)
                    %(extra_multiplier)s
                ),
                0.0
            )
            FROM mrp_routing_workcenter AS op
            JOIN mrp_workcenter wc
                ON (
                    wc.id = op.workcenter_id
                )
            JOIN mrp_bom b
                ON (
                    b.id = op.bom_id
                )
            JOIN product_template pt
                ON (
                    pt.id = b.product_tmpl_id
                )
            LEFT JOIN LATERAL (
                SELECT
                    CASE
                        WHEN (
                            COALESCE(k.capacity, 0.0) <> 0.0
                        ) THEN k.capacity
                             * COALESCE(ku.factor, 1.0)
                             / NULLIF(
                                 COALESCE(bu.factor, 1.0),
                                 0.0
                             )
                        ELSE COALESCE(
                            NULLIF(b.product_qty, 0.0),
                            1.0
                        )
                    END AS cap_qty,
                    k.time_start AS setup,
                    k.time_stop AS cleanup
                FROM (SELECT 1) AS anchor
                LEFT JOIN (
                    SELECT cap.*
                    FROM mrp_workcenter_capacity AS cap
                    WHERE (cap.workcenter_id = wc.id)
                      AND (
                          cap.product_id IS NULL
                          OR cap.product_id = COALESCE(
                              b.product_id,
                              (
                                  SELECT MIN(vpp.id)
                                  FROM product_product vpp
                                  WHERE vpp.product_tmpl_id
                                      = b.product_tmpl_id
                              )
                          )
                      )
                      AND (
                          cap.uom_id = b.uom_id
                          OR cap.uom_id = pt.uom_id
                      )
                    ORDER BY
                       (
                           COALESCE(cap.capacity, 0.0) <> 0.0
                       ) DESC,
                       (
                           cap.product_id IS NOT NULL
                       ) DESC,
                       (
                           cap.product_id IS NULL
                           AND cap.uom_id = b.uom_id
                       ) DESC,
                       (
                           cap.product_id IS NULL
                           AND cap.uom_id = pt.uom_id
                       ) DESC
                    LIMIT 1
                ) k ON TRUE
                LEFT JOIN uom_uom ku
                    ON (
                        ku.id = k.uom_id
                    )
                LEFT JOIN uom_uom bu
                    ON (
                        bu.id = b.uom_id
                    )
            ) c ON TRUE
            WHERE op.bom_id = %(bom)s
        )"""
        target_qty = 'COALESCE(NULLIF(b.product_qty, 0.0), 1.0)'
        wc_sql = SQL(
            base_sql,
            bom=table.bom_id,
            target_qty=SQL(target_qty),
            rate_col=SQL('wc.costs_hour'),
            extra_multiplier=SQL(''),
        )
        emp_sql = SQL(
            base_sql,
            bom=table.bom_id,
            target_qty=SQL(target_qty),
            rate_col=SQL('wc.employee_costs_hour'),
            extra_multiplier=SQL(
                '* COALESCE(op.employee_ratio, 1.0)'
            ),
        )
        return wc_sql, emp_sql

    def _select_dict(
        self, table: TableSQL
    ):
        selection = super()._select_dict(table)
        labor_total = self._get_op_cost(table).total_emp
        workcenter_total = self._workcenter_cost_raw(table)
        operation_raw = SQL(
            '(%s + %s)', workcenter_total, labor_total
        )
        rate = SQL('COALESCE(%s, 1.0)', table.consolidation_rate)
        expected_wc, expected_emp = (
            self._expected_operation_costs(table)
        )
        component_expected = (
            self._expected_component_cost_unit(table)
        )
        selection.update({
            'employee_cost': SQL('(%s) * %s', labor_total, rate),
            'operation_cost': SQL('(%s) * %s', operation_raw, rate),
            'unit_employee_cost': self._unit_cost_expr(
                table, labor_total
            ),
            'unit_operation_cost': self._unit_cost_expr(
                table, operation_raw
            ),
            'expected_component_cost_unit': component_expected,
            'expected_employee_cost_unit': expected_emp,
            'expected_workcenter_cost_unit': expected_wc,
            'expected_operation_cost_unit': SQL(
                '(%s + %s)', expected_wc, expected_emp
            ),
            'expected_total_cost_unit': SQL(
                '(%s + %s + %s + COALESCE(%s, 0.0))',
                component_expected,
                expected_emp,
                expected_wc,
                table.extra_cost,
            ),
        })
        return selection

    def _read_group_select(
        self, table: TableSQL, aggregate_spec: str
    ) -> SQL:
        weighted = (
            'unit_employee_cost:avg',
            'unit_operation_cost:avg',
        )
        if aggregate_spec in weighted:
            fname = aggregate_spec.split(':', 1)[0]
            produced = table.qty_produced
            return SQL(
                'COALESCE(SUM(%s * %s) / NULLIF(SUM(%s), 0.0), 0.0)',
                table[fname],
                produced,
                produced,
            )
        parent = super()
        return parent._read_group_select(table, aggregate_spec)
