# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ResGroups(models.Model):
    _inherit = "res.groups"

    def _get_light_group_xmlids(self):
        return (
            *super()._get_light_group_xmlids(),
            "hr_referral.group_hr_recruitment_referral_user",
        )
