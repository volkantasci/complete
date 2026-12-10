# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

_LINE_MODEL = "stock.move.line"


class SubcontractingQualityMoveLine(models.Model):
    _inherit = _LINE_MODEL

    def _unlink_quality_check(self) -> bool:
        commercial = self.env.user.commercial_partner_id
        if not self.env.su and commercial and commercial.is_subcontractor:
            return super(SubcontractingQualityMoveLine, self.sudo())._unlink_quality_check()
        return super()._unlink_quality_check()
