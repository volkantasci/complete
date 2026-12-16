# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class RefuseOfferWizard(models.TransientModel):
    _name = "refuse.offer.wizard"
    _description = "Refuse Salary Offer"

    offer_id = fields.Many2one(
        "hr.contract.salary.offer",
        string="Salary Offer",
        required=True,
        ondelete="cascade",
    )
    refusal_reason_id = fields.Many2one(
        "hr.contract.salary.offer.refusal.reason",
        string="Refusal Reason",
        required=True,
    )
    refusal_date = fields.Datetime(
        string="Refusal Date",
        default=fields.Datetime.now,
        required=True,
    )
    note = fields.Text(string="Additional Information")

    def action_refuse(self):
        self.ensure_one()
        self.offer_id.sudo().write(
            {
                "state": "refused",
                "refusal_reason": self.refusal_reason_id.id,
                "refusal_date": self.refusal_date,
            }
        )
        if self.note:
            self.offer_id.message_post(body=self.note)
        return {"type": "ir.actions.act_window_close"}
