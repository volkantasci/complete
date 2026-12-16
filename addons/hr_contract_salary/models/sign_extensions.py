# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class OfferSignTemplateExtension(odoo_models.Model):
    _inherit = "sign.template"

    salary_offer_count = odoo_fields.Integer(
        string='Salary Offers',
        compute="_compute_salary_usage_counts",
    )
    contract_template_count = odoo_fields.Integer(
        string='Contract Templates',
        compute="_compute_salary_usage_counts",
    )

    def _compute_salary_usage_counts(self):
        Offer = self.env["hr.contract.salary.offer"].sudo()
        Version = self.env["hr.version"].sudo()
        for template in self:
            template.salary_offer_count = Offer.search_count(
                [("sign_template_id", "=", template.id)]
            )
            template.contract_template_count = Version.search_count(
                [("sign_template_id", "=", template.id)]
            )


class OfferSignItemExtension(odoo_models.Model):
    _inherit = "sign.item"

    salary_package_benefit_id = odoo_fields.Many2one(
        "hr.contract.salary.benefit",
        string='Salary Benefit',
        ondelete="set null",
    )
    salary_package_personal_info_id = odoo_fields.Many2one(
        "hr.contract.salary.personal.info",
        string='Personal Info Field',
        ondelete="set null",
    )


class OfferSignRequestExtension(odoo_models.Model):
    _inherit = "sign.request"

    salary_offer_id = odoo_fields.Many2one(
        "hr.contract.salary.offer",
        string='Salary Offer',
        index=True,
        copy=False,
    )

    def _sign(self):
        result = super()._sign()
        for request in self:
            if request.salary_offer_id:
                request.salary_offer_id._sync_state_from_sign_requests()
        return result


class OfferSignRequestItemExtension(odoo_models.Model):
    _inherit = "sign.request.item"

    salary_offer_id = odoo_fields.Many2one(
        related="sign_request_id.salary_offer_id",
        string='Salary Offer',
        readonly=True,
    )


class OfferSignDocumentWizard(odoo_models.TransientModel):
    _inherit = "hr.contract.sign.document.wizard"

    salary_offer_id = odoo_fields.Many2one(
        "hr.contract.salary.offer",
        string='Salary Offer',
    )

    def validate_signature(self):
        result = super().validate_signature()
        offer = self.salary_offer_id
        if offer:
            if isinstance(result, odoo_models.BaseModel):
                result.sudo().write({"salary_offer_id": offer.id})
            if not isinstance(result, dict):
                offer._sync_state_from_sign_requests()
        return result
