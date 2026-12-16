# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class OfferSignatureParty(odoo_models.Model):
    _name = "hr.contract.signatory"
    _description = "Contract Signatory"
    _order = "order, id"

    name = odoo_fields.Char(
        string='Signatory', compute="_compute_name"
    )
    sign_role_id = odoo_fields.Many2one(
        "sign.item.role",
        string='Sign Role',
        required=True,
        ondelete="restrict",
    )
    signatory = odoo_fields.Selection(
        selection=[
            ("employee", "Employee"),
            ("hr", "HR Responsible"),
            ("partner", "Specific Partner"),
        ],
        string='Signer Type',
        required=True,
        default="employee",
    )
    partner_id = odoo_fields.Many2one(
        "res.partner",
        string='Partner',
        help='Used when the signer type is a specific partner.',
    )
    contract_template_id = odoo_fields.Many2one(
        "hr.version",
        string='Contract Template',
        ondelete="cascade",
        index=True,
    )
    update_contract_template_id = odoo_fields.Many2one(
        "hr.version",
        string='Contract Update Template',
        ondelete="cascade",
        index=True,
    )
    offer_id = odoo_fields.Many2one(
        "hr.contract.salary.offer",
        string='Salary Offer',
        ondelete="cascade",
        index=True,
    )
    order = odoo_fields.Integer(string='Order', default=1)

    def _compute_name(self):
        labels = dict(self._fields["signatory"].selection)
        for signatory in self:
            base = labels.get(signatory.signatory, "")
            if (
                signatory.signatory == "partner"
                and signatory.partner_id
            ):
                base = signatory.partner_id.display_name
            elif signatory.signatory == "hr":
                base = self.env._('HR Responsible')
            elif signatory.signatory == "employee":
                base = self.env._('Employee')
            signatory.name = base
