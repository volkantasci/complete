# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    hr_referral_background = fields.Image(
        related="company_id.hr_referral_background", readonly=False
    )

    def restore_default_referral_background(
        self,
    ):
        self.ensure_one()
        company = self.company_id
        default = self.env["res.company"]._default_referral_background()
        company.write({"hr_referral_background": default})
        return True
