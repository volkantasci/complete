# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as of
from odoo import models

_PO_MODEL = "purchase.order"
_QA_USER_GROUP = "quality.group_quality_user"


class PurchaseOrderQuality(models.Model):
    _inherit = _PO_MODEL

    quality_check_count = of.Integer(
        string="Vendor Quality Checks",
        related="partner_id.quality_check_count",
        groups=_QA_USER_GROUP,
    )
    quality_rate = of.Float(
        string="Quality Rate",
        related="partner_id.quality_rate",
        groups=_QA_USER_GROUP,
    )

    def action_see_quality_rate(self) -> dict:
        self.ensure_one()
        return self.partner_id.action_see_quality_rate()
