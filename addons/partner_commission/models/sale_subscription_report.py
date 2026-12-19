# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class SaleSubscriptionReport(
    models.Model):
    _inherit = 'sale.subscription.report'

    def _select_dict(self, table):
        select = super()._select_dict(table)
        select.setdefault("referrer_id", table.order_id.referrer_id)
        select.setdefault("commission_plan_id", table.order_id.commission_plan_id)
        return select

    def _groupby_list(self, table):
        groupby = super()._groupby_list(table)
        for column in (
            table.order_id.referrer_id,
            table.order_id.commission_plan_id,
        ):
            if column not in groupby:
                groupby.append(column)
        return groupby
