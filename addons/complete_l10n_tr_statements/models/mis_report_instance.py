# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

# rows that are not lines of the communiqué's form: they show only when they have an amount,
# also with "Show All Lines"
ONLY_WITH_AMOUNT = ("out_assets", "out_liabs", "check", "is_outside")


class MisReportInstance(models.Model):
    _inherit = "mis.report.instance"

    tr_st_show_all_lines = fields.Boolean(
        string="Show All Lines",
        help="Show the lines without amounts too, as the printed form of the communiqué does.",
    )

    def _compute_matrix(self):
        matrix = super()._compute_matrix()
        if self.tr_st_show_all_lines:
            for row in matrix.iter_rows():
                if row.style_props.hide_always:
                    continue
                if row.kpi.name in ONLY_WITH_AMOUNT and not row.account_id:
                    continue
                row.style_props.hide_empty = False
        return matrix
