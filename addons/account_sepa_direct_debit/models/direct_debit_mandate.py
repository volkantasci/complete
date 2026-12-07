# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""SEPA CORE/B2B rulebook fields, IBAN enforcement, and 36-month dormancy on mandates."""

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.bank_account_number import validate_iban

_SDD_SCHEME_LABELS = [
    ("CORE", "CORE (For consumers, refund possible)"),
    ("B2B", "B2B (Business only, no refund)"),
]
_MAX_DEBTOR_ID_LEN = 35
_DORMANCY_MONTHS = 36
_SEPA_MIN_NOTICE_DAYS = 2


class AccountDirectDebitMandate(models.Model):
    _inherit = "account.direct.debit.mandate"

    mandate_type = fields.Selection(
        selection_add=[("sepa", "SEPA")], ondelete={"sepa": "set default"}
    )
    sdd_scheme = fields.Selection(
        _SDD_SCHEME_LABELS,
        "SDD Scheme",
        default="CORE",
        required=True,
        tracking=True,
        help=(
            "CORE covers consumers and businesses with an 8-week refund window; "
            "B2B applies strictly to businesses without bank refund rights."
        ),
    )
    sdd_debtor_id_code = fields.Char(
        "SEPA Debtor Identifier",
        help="Optional debtor code written into ISO 20022 Debtor Id (up to 35 characters).",
    )

    @api.depends("company_id.account_fiscal_country_id", "company_id.country_id", "company_id")
    def _compute_mandate_type(self):
        zone = self.env.ref("base.sepa_zone", raise_if_not_found=False)
        sepa_country_ids = frozenset(zone.country_ids.ids) if zone else frozenset()
        for rec in self:
            ref_country = rec.company_id.account_fiscal_country_id or rec.company_id.country_id
            if ref_country and ref_country.id in sepa_country_ids:
                rec.mandate_type = "sepa"
            elif not rec.mandate_type:
                rec.mandate_type = "generic"

    def _get_min_pre_notification_days(self):
        self.ensure_one()
        return (
            _SEPA_MIN_NOTICE_DAYS
            if self.mandate_type == "sepa"
            else super()._get_min_pre_notification_days()
        )

    @api.constrains("sdd_debtor_id_code")
    def _check_sdd_debtor_id_code(self):
        for rec in self:
            if rec.sdd_debtor_id_code and len(rec.sdd_debtor_id_code) > _MAX_DEBTOR_ID_LEN:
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
        if self.mandate_type != "sepa":
            return
        acct = self.partner_bank_id
        if acct.account_type != "iban":
            raise UserError(
                _(
                    "Customer bank account '%(acc)s' must be a valid IBAN for SEPA Direct Debit.",
                    acc=acct.display_name,
                )
            )
        validate_iban(self.env, acct.account_number or "")

    def _get_default_send_template(self):
        self.ensure_one()
        if self.mandate_type == "sepa":
            return self.env.ref(
                "account_sepa_direct_debit.mail_template_sepa_mandate_send",
                raise_if_not_found=False,
            )
        return super()._get_default_send_template()

    def _get_expiry_date_per_mandate(self):
        deadlines = super()._get_expiry_date_per_mandate()
        for rec in self.filtered(lambda r: r.mandate_type == "sepa"):
            activity_dates = [
                p.date
                for p in rec.payment_ids
                if p.date and (p.state == "reconciled" or (p.state == "paid" and p.is_matched))
            ]
            last_used = max(activity_dates) if activity_dates else rec.start_date
            lapsed_on = last_used + relativedelta(months=_DORMANCY_MONTHS) if last_used else False
            stated = deadlines.get(rec.id)
            deadlines[rec.id] = (
                min(stated, lapsed_on) if (stated and lapsed_on) else (stated or lapsed_on)
            )
        return deadlines
