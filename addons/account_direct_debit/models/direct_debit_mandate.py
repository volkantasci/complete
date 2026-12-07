# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import uuid
from datetime import timedelta

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError


def _default_mandate_reference(_rec=None):
    stamp = fields.Datetime.now().strftime("%Y%m%d%H%M%S")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"DDM-{stamp}-{suffix}"


class AccountDirectDebitMandate(models.Model):
    _name = "account.direct.debit.mandate"
    _description = "Direct Debit Mandate"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]
    _order = "start_date, id"

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        "The direct debit mandate identifier must be globally unique.",
    )

    name = fields.Char(
        string="Identifier",
        required=True,
        copy=False,
        default=_default_mandate_reference,
        tracking=True,
        help="Unique authorization reference assigned to this customer mandate.",
    )
    mandate_type = fields.Selection(
        selection=[("generic", "Direct Debit")],
        string="Mandate Type",
        default="generic",
        compute="_compute_mandate_type",
        store=True,
        readonly=False,
        required=True,
        help="Direct debit scheme family governing this authorization.",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("active", "Active"),
            ("cancelled", "Cancelled"),
            ("revoked", "Revoked"),
            ("closed", "Closed"),
        ],
        string="State",
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    is_sent = fields.Boolean(
        string="Sent to customer",
        default=False,
        tracking=True,
        copy=False,
    )
    one_off = fields.Boolean(
        string="One-off Mandate",
        default=False,
        help="Automatically close this mandate after its first collection is confirmed.",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        required=True,
        index=True,
        check_company=True,
        tracking=True,
        help="Customer granting permission to debit their bank account.",
    )
    commercial_partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="partner_id.commercial_partner_id",
        store=True,
        readonly=True,
    )
    partner_bank_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank Account",
        domain="[('partner_id', '=', partner_id)]",
        check_company=True,
        tracking=True,
        help="Trusted bank account owned by the customer for direct debit pulls.",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
        help="Creditor company authorized to initiate collections.",
    )
    start_date = fields.Date(
        string="Start Date",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        help="Date from which this authorization takes effect.",
    )
    end_date = fields.Date(
        string="End Date",
        tracking=True,
        help="Optional final date after which this mandate automatically closes.",
    )
    pre_notification_period = fields.Integer(
        string="Pre-notification",
        compute="_compute_pre_notification_period",
        store=True,
        readonly=False,
        default=2,
        help="Minimum advance notice in calendar days given to the customer before debiting.",
    )
    expiration_warning_already_sent = fields.Boolean(
        string="Expiry Notice Sent",
        default=False,
        readonly=True,
        copy=False,
    )
    last_validity_check_time = fields.Datetime(
        string="Last Validity Check",
        readonly=True,
        copy=False,
    )
    payment_ids = fields.One2many(
        comodel_name="account.payment",
        inverse_name="mandate_id",
        string="Payments",
        readonly=True,
    )
    payments_to_collect_nber = fields.Integer(
        string="Collections",
        compute="_compute_mandate_counters",
    )
    paid_invoice_ids = fields.Many2many(
        comodel_name="account.move",
        string="Paid Invoices",
        compute="_compute_mandate_counters",
    )
    paid_invoices_nber = fields.Integer(
        string="Invoices Paid",
        compute="_compute_mandate_counters",
    )
    mandate_pdf_file = fields.Binary(
        string="Mandate PDF",
        attachment=True,
        copy=False,
    )
    alerts = fields.Json(
        string="Alerts",
        compute="_compute_alerts",
    )

    @api.depends("company_id")
    def _compute_mandate_type(self):
        for mandate in self:
            if not mandate.mandate_type:
                mandate.mandate_type = "generic"

    @api.depends("mandate_type")
    def _compute_pre_notification_period(self):
        for mandate in self:
            min_days = mandate._get_min_pre_notification_days()
            if (mandate.pre_notification_period or 0) < min_days:
                mandate.pre_notification_period = min_days

    def _get_min_pre_notification_days(self):
        self.ensure_one()
        return 0

    @api.depends("payment_ids.state", "payment_ids.reconciled_invoice_ids")
    def _compute_mandate_counters(self):
        for mandate in self:
            valid_payments = mandate.payment_ids.filtered(
                lambda p: p.state in ("paid", "reconciled")
            )
            mandate.payments_to_collect_nber = len(valid_payments)
            invoices = valid_payments.mapped("reconciled_invoice_ids").filtered(
                lambda m: m.move_type in ("out_invoice", "in_refund")
            )
            mandate.paid_invoice_ids = invoices
            mandate.paid_invoices_nber = len(invoices)

    @api.depends("partner_id", "partner_id.commercial_partner_id")
    def _compute_alerts(self):
        for mandate in self:
            data = {}
            if (
                mandate.partner_id
                and mandate.partner_id.commercial_partner_id
                and mandate.partner_id != mandate.partner_id.commercial_partner_id
            ):
                parent = mandate.partner_id.commercial_partner_id
                data["non_commercial_partner"] = {
                    "level": "warning",
                    "message": _(
                        "This contact is linked to parent organization %(parent)s. "
                        "Verify whether the mandate belongs directly on the parent record.",
                        parent=parent.display_name,
                    ),
                    "action_text": _("Open parent contact"),
                    "action": {
                        "type": "ir.actions.act_window",
                        "res_model": "res.partner",
                        "res_id": parent.id,
                        "view_mode": "form",
                        "views": [[False, "form"]],
                    },
                }
            mandate.alerts = data or False

    def _compute_display_name(self):
        for mandate in self:
            mandate.display_name = mandate.partner_id.name or mandate.name or _("New Mandate")

    @api.onchange("partner_id")
    def _onchange_partner_id_pick_bank(self):
        for mandate in self:
            if not mandate.partner_id:
                mandate.partner_bank_id = False
            elif mandate.partner_bank_id.partner_id != mandate.partner_id:
                mandate.partner_bank_id = mandate.partner_id.bank_ids[:1]

    @api.constrains("start_date", "end_date")
    def _check_dates(self):
        for mandate in self:
            if mandate.end_date and mandate.start_date and mandate.end_date < mandate.start_date:
                raise ValidationError(_("Mandate end date cannot be earlier than the start date."))

    @api.constrains("partner_id", "partner_bank_id")
    def _check_bank_owner(self):
        for mandate in self:
            if mandate.partner_bank_id and mandate.partner_bank_id.partner_id != mandate.partner_id:
                raise ValidationError(
                    _(
                        "The selected bank account must belong to customer %(partner)s.",
                        partner=mandate.partner_id.display_name,
                    )
                )

    @api.constrains("pre_notification_period", "mandate_type")
    def _check_pre_notification_period(self):
        for mandate in self:
            min_days = mandate._get_min_pre_notification_days()
            if mandate.pre_notification_period < min_days:
                raise ValidationError(
                    _(
                        "Pre-notification notice must be at least %(days)s day(s) "
                        "for this mandate type.",
                        days=min_days,
                    )
                )

    def unlink(self):
        non_draft = self.filtered(lambda m: m.state != "draft")
        if non_draft:
            raise UserError(
                _(
                    "Only draft direct debit mandates may be deleted. "
                    "Close or cancel active records instead."
                )
            )
        return super().unlink()

    def _check_customer_details_for_mandate(self):
        self.ensure_one()
        if not self.partner_id.country_id:
            action = {
                "type": "ir.actions.act_window",
                "res_model": "res.partner",
                "res_id": self.partner_id.id,
                "view_mode": "form",
                "views": [[False, "form"]],
            }
            raise RedirectWarning(
                _(
                    "Customer %(partner)s requires a country before sending "
                    "or validating this mandate.",
                    partner=self.partner_id.display_name,
                ),
                action,
                _("Open Customer"),
            )

    def _check_before_validation(self):
        self.ensure_one()
        self._check_customer_details_for_mandate()
        if not self.partner_bank_id:
            raise UserError(_("Assign a customer bank account before activating this mandate."))
        if not self.partner_bank_id.with_company(self.company_id).allow_out_payment:
            action = {
                "type": "ir.actions.act_window",
                "res_model": "res.partner.bank",
                "res_id": self.partner_bank_id.id,
                "view_mode": "form",
                "views": [[False, "form"]],
            }
            raise RedirectWarning(
                _(
                    "Bank account %(acc)s must be marked as Trusted before activation. "
                    "Review the account details (requires bank-validation rights).",
                    acc=self.partner_bank_id.display_name,
                ),
                action,
                _("Review Bank Account"),
            )

    def _get_default_send_template(self):
        self.ensure_one()
        return self.env.ref(
            "account_direct_debit.mail_template_mandate_send", raise_if_not_found=False
        )

    def action_send_and_print(self):
        self.ensure_one()
        self._check_customer_details_for_mandate()
        template = self._get_default_send_template()
        wizard = self.env["account.mandate.send.wizard"].create(
            {
                "mandate_id": self.id,
                "template_id": template.id if template else False,
                "recipient_ids": [(6, 0, self.partner_id.ids)],
            }
        )
        return {
            "name": _("Send"),
            "type": "ir.actions.act_window",
            "res_model": "account.mandate.send.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

    def action_validate_mandate(self):
        if not self.env.su and not self.env.user.has_group("account.group_validate_bank_account"):
            raise AccessError(
                _(
                    "Validating a direct debit mandate requires the Validate Bank Accounts "
                    "permission."
                )
            )
        for mandate in self:
            if mandate.state != "draft":
                raise UserError(_("Only draft mandates can be validated."))
            mandate._check_before_validation()
            mandate.state = "active"
        return True

    def _confirm(self):
        for mandate in self:
            if mandate.state == "draft":
                if mandate.partner_bank_id and not mandate.partner_bank_id.allow_out_payment:
                    mandate.partner_bank_id.sudo().allow_out_payment = True
                mandate.state = "active"
        return True

    def action_cancel_mandate(self):
        for mandate in self:
            if mandate.state != "draft":
                raise UserError(_("Only draft mandates can be cancelled."))
            mandate.state = "cancelled"
        return True

    def action_close_mandate(self):
        today = fields.Date.context_today(self)
        for mandate in self:
            if mandate.state != "active":
                raise UserError(_("Only active mandates can be closed."))
            vals = {"state": "closed"}
            if not mandate.end_date or mandate.end_date > today:
                vals["end_date"] = today
            mandate.write(vals)
        return True

    def action_revoke_mandate(self):
        for mandate in self:
            if mandate.state != "active":
                raise UserError(_("Only active mandates can be revoked."))
            mandate.state = "revoked"
        return True

    def action_view_paid_invoices(self):
        self.ensure_one()
        return {
            "name": _("Invoices Paid"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.paid_invoice_ids.ids)],
            "context": {"create": False},
        }

    def action_view_payments_to_collect(self):
        self.ensure_one()
        valid_ids = self.payment_ids.filtered(lambda p: p.state in ("paid", "reconciled")).ids
        return {
            "name": _("Collections"),
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("id", "in", valid_ids)],
            "context": {"create": False},
        }

    @api.model
    def _get_usable_mandate_domain(self, company_id, partner_id, date, mandate_type=None):
        commercial_id = (
            self.env["res.partner"].browse(partner_id).commercial_partner_id.id
            if isinstance(partner_id, int)
            else partner_id.commercial_partner_id.id
        )
        comp_id = company_id if isinstance(company_id, int) else company_id.id
        ref_date = date or fields.Date.context_today(self)
        domain = [
            ("state", "=", "active"),
            ("company_id", "=", comp_id),
            ("commercial_partner_id", "=", commercial_id),
            ("start_date", "<=", ref_date),
            "|",
            ("end_date", "=", False),
            ("end_date", ">=", ref_date),
        ]
        if mandate_type:
            domain.append(("mandate_type", "=", mandate_type))
        return domain

    @api.model
    def _get_usable_mandate(self, company_id, partner_id, date, mandate_type=None):
        if not company_id or not partner_id:
            return self.browse()
        domain = self._get_usable_mandate_domain(
            company_id, partner_id, date, mandate_type=mandate_type
        )
        return self.search(domain, order="start_date desc, id desc", limit=1)

    def _get_expiry_date_per_mandate(self):
        return {mandate.id: mandate.end_date for mandate in self}

    def _update_and_partition_state_by_validity(self):
        today = fields.Date.context_today(self)
        now = fields.Datetime.now()
        expiry_map = self._get_expiry_date_per_mandate()
        expired = self.browse()
        still_active = self.browse()
        for mandate in self.filtered(lambda m: m.state == "active"):
            exp_date = expiry_map.get(mandate.id)
            if exp_date and exp_date < today:
                expired |= mandate
            else:
                still_active |= mandate
        if expired:
            expired.write({"state": "closed", "last_validity_check_time": now})
        if still_active:
            still_active.write({"last_validity_check_time": now})
        return still_active, expired

    def _get_expiry_reminder_template(self):
        self.ensure_one()
        return self.env.ref(
            "account_direct_debit.mail_template_mandate_expiry_warning",
            raise_if_not_found=False,
        )

    @api.model
    def cron_update_and_remind_expired_mandates(self, batch_size=1000):
        today = fields.Date.context_today(self)
        warn_cutoff = today + timedelta(days=30)
        offset = 0
        while True:
            batch = self.search(
                [("state", "=", "active")],
                order="id asc",
                offset=offset,
                limit=batch_size,
            )
            if not batch:
                break
            expiry_map = batch._get_expiry_date_per_mandate()
            still_active, expired = batch._update_and_partition_state_by_validity()
            for mandate in still_active:
                exp_date = expiry_map.get(mandate.id)
                if exp_date and today <= exp_date <= warn_cutoff:
                    if not mandate.expiration_warning_already_sent:
                        body = Markup("<p>%s <strong>%s</strong> (%s: %s).</p>") % (
                            _("Direct debit mandate scheduled to expire on"),
                            exp_date,
                            _("Reference"),
                            mandate.name,
                        )
                        mandate.message_post(
                            body=body,
                            subject=_("Direct Debit Mandate Expiration Notice: %s", mandate.name),
                            message_type="notification",
                            subtype_xmlid="mail.mt_note",
                        )
                        mandate.expiration_warning_already_sent = True
                elif mandate.expiration_warning_already_sent and (
                    not exp_date or exp_date > warn_cutoff
                ):
                    mandate.expiration_warning_already_sent = False
            # Adjust offset only by records remaining active (expired left domain)
            offset += len(still_active)
            if len(batch) < batch_size:
                break
        return True
