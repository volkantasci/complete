# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

from ..models.quality_check import QC_TEMPLATE_MODEL

WIZ_TPL_PATH = "current_check_id.worksheet_template_id"


class QcWsQualityCheckWizard(models.TransientModel):
    _inherit = "quality.check.wizard"

    worksheet_template_id = fields.Many2one(
        QC_TEMPLATE_MODEL, readonly=True, related=WIZ_TPL_PATH
    )

    def _open_step_popup(self):
        wiz = self.ensure_one() or self
        active_chk = wiz.current_check_id
        if active_chk.test_type == "worksheet":
            return active_chk._open_worksheet_with_wizard(wiz)
        return super()._open_step_popup()
