# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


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
                if not row.style_props.hide_always:
                    row.style_props.hide_empty = False
        return matrix
