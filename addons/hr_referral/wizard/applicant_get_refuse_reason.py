# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ApplicantGetRefuseReason(models.TransientModel):
    _inherit = "applicant.get.refuse.reason"

    def action_refuse_reason_apply(self):
        applicants = self.applicant_ids
        if self.duplicates and self.duplicate_applicant_ids:
            applicants |= self.duplicate_applicant_ids
        result = super().action_refuse_reason_apply()
        for applicant in applicants:
            if not applicant.ref_user_id:
                continue
            applicant.sudo().write({"referral_state": "closed"})
            applicant._send_notification(gained_points=0, event="refused")
        return result
