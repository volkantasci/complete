# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import UserError


class UtmCampaign(models.Model):
    _inherit = "utm.campaign"

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked_jobs(
        self,
    ):
        jobs = self.env["hr.job"].sudo().search([("utm_campaign_id", "in", self.ids)])
        if jobs:
            raise UserError(
                self.env._(
                    "This campaign cannot be removed because it is linked to "
                    "job position(s): %(jobs)s",
                    jobs=", ".join(jobs.mapped("name")),
                )
            )
