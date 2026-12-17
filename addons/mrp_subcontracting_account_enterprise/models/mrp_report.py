# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import namedtuple

from odoo import fields, models
from odoo.models import TableSQL
from odoo.tools import SQL

SubCost = namedtuple("SubCost", ["total"])


class MrpReport(models.Model):
    _inherit = "mrp.report"

    subcontracting_cost = fields.Monetary(
        string="Total Subcontracting Cost", readonly=True,
        help="Total cost charged by the subcontractor for the finished quantities.",
    )
    unit_subcontracting_cost = fields.Monetary(
        string="Total Subcontracting Cost / Unit",
        readonly=True,
        aggregator="avg",
        help="Subcontracting cost per produced unit.",
    )

    def _get_sub_cost(self, table: TableSQL) -> SubCost:
        total = SQL(
            """(
                SELECT COALESCE(
                    SUM(COALESCE(sm.quantity, 0.0) * COALESCE(dest.price_unit, 0.0)),
                    0.0
                )
                FROM stock_move sm
                JOIN stock_move_move_rel rel ON rel.move_orig_id = sm.id
                JOIN stock_move dest ON dest.id = rel.move_dest_id
                WHERE sm.production_id = %s
                  AND sm.state = 'done'
                  AND dest.is_subcontract IS TRUE
            )""",
            table.id,
        )
        return SubCost(total=total)

    def _total_cost(self, table: TableSQL) -> SQL:
        return SQL("(%s + %s)", super()._total_cost(table), self._get_sub_cost(table).total)

    def _select_dict(self, table: TableSQL):
        select_dict = super()._select_dict(table)
        sub_raw = self._get_sub_cost(table).total
        rate = SQL("COALESCE(%s, 1.0)", table.consolidation_rate)
        select_dict.update({
            "subcontracting_cost": SQL("(%s) * %s", sub_raw, rate),
            "unit_subcontracting_cost": self._unit_cost_expr(table, sub_raw),
        })
        return select_dict

    def _read_group_select(self, table: TableSQL, aggregate_spec: str) -> SQL:
        if aggregate_spec == "unit_subcontracting_cost:avg":
            return SQL(
                "COALESCE(SUM(%s * %s) / NULLIF(SUM(%s), 0.0), 0.0)",
                table.unit_subcontracting_cost,
                table.qty_produced,
                table.qty_produced,
            )
        return super()._read_group_select(table, aggregate_spec)
