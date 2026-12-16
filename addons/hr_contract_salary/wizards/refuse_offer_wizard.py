# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class DeclineOfferTransient(odoo_models.TransientModel):
    _name = "refuse.offer.wizard"
    _description = "Refuse Salary Offer"

    offer_id = odoo_fields.Many2one(
        "hr.contract.salary.offer",
        string='Salary Offer',
        required=True,
        ondelete="cascade",
    )
    refusal_reason_id = odoo_fields.Many2one(
        "hr.contract.salary.offer.refusal.reason",
        string='Refusal Reason',
        required=True,
    )
    refusal_date = odoo_fields.Datetime(
        string='Refusal Date',
        default=odoo_fields.Datetime.now,
        required=True,
    )
    note = odoo_fields.Text(string='Additional Information')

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
