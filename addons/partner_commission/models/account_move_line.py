# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_commission_rule(self) -> models.BaseModel:
        self.ensure_one()
        order = self.move_id._get_sale_order_for_invoice_line(self)
        if not order:
            plan = self.move_id.referrer_id.commission_plan_id
            if not plan:
                return self.env["commission.rule"]
            return plan._match_rules(self.product_id, False, False)
        plan = order.commission_plan_id or order.referrer_id.commission_plan_id
        if not plan:
            return self.env["commission.rule"]
        return plan._match_rules(
            self.product_id,
            order.sale_order_template_id,
            order.pricelist_id,
        )
