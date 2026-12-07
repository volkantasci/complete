# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.bank_account_number import validate_iban


class AccountDirectDebitMandate(models.Model):
    _inherit = "account.direct.debit.mandate"

    mandate_type = fields.Selection(
        selection_add=[("sepa", "SEPA")],
        ondelete={"sepa": "set default"},
    )
    sdd_scheme = fields.Selection(
        selection=[
            ("CORE", "CORE (For consumers, refund possible)"),
            ("B2B", "B2B (Business only, no refund)"),
        ],
        string="SDD Scheme",
        default="CORE",
        required=True,
        tracking=True,
        help=(
            "CORE covers consumers and businesses with an 8-week refund right; "
            "B2B applies strictly to companies without refund rights."
        ),
    )
    sdd_debtor_id_code = fields.Char(
        string="SEPA Debtor Identifier",
        help="Optional code written in ISO 20022 Debtor Id (max 35 characters).",
    )

    @api.depends("company_id", "company_id.account_fiscal_country_id", "company_id.country_id")
    def _compute_mandate_type(self):
        sepa_zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        sepa_ids = set(sepa_zone.country_ids.ids) if sepa_zone else set()
        for mandate in self:
            country = mandate.company_id.account_fiscal_country_id or mandate.company_id.country_id
            if country and country.id in sepa_ids:
                mandate.mandate_type = "sepa"
            elif not mandate.mandate_type:
                mandate.mandate_type = "generic"

    def _get_min_pre_notification_days(self):
        self.ensure_one()
        if self.mandate_type == "sepa":
            return 2
        return super()._get_min_pre_notification_days()

    @api.constrains("sdd_debtor_id_code")
    def _check_sdd_debtor_id_code(self):
        for mandate in self:
            if mandate.sdd_debtor_id_code and len(mandate.sdd_debtor_id_code) > 35:
                raise ValidationError(
                    _("SEPA Debtor Identifier must contain at most 35 characters.")
                )

    def _check_sepa_b2b_company(self):
        self.ensure_one()
        if (
            self.mandate_type == "sepa"
            and self.sdd_scheme == "B2B"
            and not self.partner_id.is_company
        ):
            raise UserError(
                _(
                    "SEPA B2B Direct Debit mandates require a company customer. "
                    "Switch '%(partner)s' to a company or select the CORE scheme.",
                    partner=self.partner_id.display_name,
                )
            )

    def _check_customer_details_for_mandate(self):
        super()._check_customer_details_for_mandate()
        self._check_sepa_b2b_company()

    def _check_before_validation(self):
        super()._check_before_validation()
        if self.mandate_type == "sepa":
            bank = self.partner_bank_id
            if bank.account_type != "iban":
                raise UserError(
                    _(
                        "Customer bank account '%(acc)s' must be a valid IBAN "
                        "for SEPA Direct Debit.",
                        acc=bank.display_name,
                    )
                )
            validate_iban(self.env, bank.account_number or "")

    def _get_default_send_template(self):
        self.ensure_one()
        if self.mandate_type == "sepa":
            return self.env.ref(
                "account_sepa_direct_debit.mail_template_sepa_mandate_send",
                raise_if_not_found=False,
            )
        return super()._get_default_send_template()

    def _get_expiry_date_per_mandate(self):
        result = super()._get_expiry_date_per_mandate()
        for mandate in self.filtered(lambda m: m.mandate_type == "sepa"):
            reconciled_dates = [
                p.date
                for p in mandate.payment_ids
                if p.state == "reconciled" or (p.state == "paid" and p.is_matched)
                if p.date
            ]
            anchor = max(reconciled_dates) if reconciled_dates else mandate.start_date
            dormancy_limit = anchor + relativedelta(months=36) if anchor else False
            explicit_end = result.get(mandate.id)
            if explicit_end and dormancy_limit:
                result[mandate.id] = min(explicit_end, dormancy_limit)
            else:
                result[mandate.id] = explicit_end or dormancy_limit
        return result
