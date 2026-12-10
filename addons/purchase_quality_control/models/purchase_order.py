# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from typing import Any

from odoo import fields as of
from odoo import models

_PO_MODEL = "purchase.order"
_QA_USER_GROUP = "quality.group_quality_user"


class PurchaseOrderQuality(models.Model):
    _inherit = _PO_MODEL

    quality_check_count = of.Integer(
        groups=_QA_USER_GROUP,
        related="partner_id.quality_check_count",
        string="Vendor Quality Checks",
    )
    quality_rate = of.Float(
        groups=_QA_USER_GROUP,
        related="partner_id.quality_rate",
        string="Quality Rate",
    )

    def action_see_quality_rate(self) -> dict[str, Any]:
        self.ensure_one()
        supplier = self.partner_id
        return supplier.action_see_quality_rate()
