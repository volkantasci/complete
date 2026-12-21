# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models


class AccountTax(models.Model):
    _inherit = "account.tax"

    def _prepare_base_line_tax_repartition_grouping_key(
        self, base_line, base_line_grouping_key, tax_data, tax_rep_data
    ):
        result = super()._prepare_base_line_tax_repartition_grouping_key(
            base_line, base_line_grouping_key, tax_data, tax_rep_data
        )
        record = base_line.get("record")
        if getattr(record, "_name", None) == "account.move.line":
            move = record.move_id
            if (
                move.is_tax_computed_externally
                and move.state == "draft"
                and not move._external_tax_is_downpayment()
            ):
                result["__keep_zero_line"] = True
        return result
