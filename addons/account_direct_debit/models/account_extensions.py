# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError


class ResPartner(models.Model):
    _inherit = "res.partner"

    mandate_ids = fields.One2many(
        comodel_name="account.direct.debit.mandate",
        inverse_name="partner_id",
        string="Direct Debit Mandates",
    )
    mandate_count = fields.Integer(
        string="Mandate Count",
        compute="_compute_mandate_count",
    )

    @api.depends("mandate_ids")
    def _compute_mandate_count(self):
        counts = self.env["account.direct.debit.mandate"]._read_group(
            [("partner_id", "in", self.ids)],
            groupby=["partner_id"],
            aggregates=["__count"],
        )
        mapping = {partner.id: count for partner, count in counts}
        for partner in self:
            partner.mandate_count = mapping.get(partner.id, 0)

    def action_open_mandates(self):
        self.ensure_one()
        return {
            "name": _("Direct Debit Mandates"),
            "type": "ir.actions.act_window",
            "res_model": "account.direct.debit.mandate",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }


class AccountPaymentMethod(models.Model):
    _inherit = "account.payment.method"

    @api.model
    def _get_mandate_type_per_code(self):
        return {}


class AccountMove(models.Model):
    _inherit = "account.move"

    has_usable_mandate = fields.Boolean(
        string="Has Mandate",
        compute="_compute_has_usable_mandate",
        search="_search_has_usable_mandate",
    )

    def _compute_has_usable_mandate(self):
        mandate_model = self.env["account.direct.debit.mandate"]
        for move in self:
            if move.move_type not in ("out_invoice", "in_refund") or not move.commercial_partner_id:
                move.has_usable_mandate = False
                continue
            ref_date = move.invoice_date or move.date or fields.Date.context_today(move)
            move.has_usable_mandate = bool(
                mandate_model._get_usable_mandate(
                    move.company_id.id, move.commercial_partner_id.id, ref_date
                )
            )

    @api.model
    def _search_has_usable_mandate(self, operator, value):
        if operator not in ("=", "!="):
            raise UserError(_("Unsupported operator for Has Mandate filter."))
        want_true = (operator == "=" and bool(value)) or (operator == "!=" and not bool(value))
        candidates = self.search([("move_type", "in", ("out_invoice", "in_refund"))])
        matching_ids = candidates.filtered("has_usable_mandate").ids
        if want_true:
            return [("id", "in", matching_ids)]
        return [("id", "not in", matching_ids)]


class AccountPayment(models.Model):
    _inherit = "account.payment"

    mandate_id = fields.Many2one(
        comodel_name="account.direct.debit.mandate",
        string="Originating mandate",
        index="btree_not_null",
        check_company=True,
        copy=False,
        help="Active customer direct debit mandate authorizing this collection.",
    )
    needs_mandate_of_type = fields.Char(
        compute="_compute_needs_mandate_of_type",
    )

    @api.depends("payment_type", "payment_method_code")
    def _compute_needs_mandate_of_type(self):
        mapping = self.env["account.payment.method"]._get_mandate_type_per_code()
        for pay in self:
            if pay.payment_type == "inbound" and pay.payment_method_code in mapping:
                pay.needs_mandate_of_type = mapping[pay.payment_method_code]
            else:
                pay.needs_mandate_of_type = False

    def _resolve_usable_mandate(self):
        self.ensure_one()
        if not self.needs_mandate_of_type or not self.partner_id:
            return self.env["account.direct.debit.mandate"]
        return self.env["account.direct.debit.mandate"]._get_usable_mandate(
            self.company_id,
            self.partner_id,
            self.date or fields.Date.context_today(self),
            mandate_type=self.needs_mandate_of_type,
        )

    @api.onchange("partner_id", "date", "payment_method_line_id", "company_id")
    def _onchange_mandate_defaults(self):
        for pay in self:
            if pay.needs_mandate_of_type:
                mandate = pay._resolve_usable_mandate()
                pay.mandate_id = mandate
                if mandate and mandate.partner_bank_id:
                    pay.return_partner_bank_id = mandate.partner_bank_id
            else:
                pay.mandate_id = False

    def _validate_mandate_for_posting(self):
        self.ensure_one()
        if not self.needs_mandate_of_type:
            return
        mandate = self.mandate_id or self._resolve_usable_mandate()
        if mandate and not self.mandate_id:
            self.mandate_id = mandate
        if mandate and mandate.partner_bank_id and not self.return_partner_bank_id:
            self.return_partner_bank_id = mandate.partner_bank_id
        pay_date = self.date or fields.Date.context_today(self)
        is_valid = (
            mandate
            and mandate.state == "active"
            and mandate.mandate_type == self.needs_mandate_of_type
            and mandate.start_date <= pay_date
            and (not mandate.end_date or mandate.end_date >= pay_date)
        )
        if not is_valid:
            action = {
                "type": "ir.actions.act_window",
                "res_model": "account.direct.debit.mandate",
                "view_mode": "form",
                "views": [[False, "form"]],
                "context": {
                    "default_partner_id": self.partner_id.id,
                    "default_company_id": self.company_id.id,
                    "default_mandate_type": self.needs_mandate_of_type,
                },
            }
            raise RedirectWarning(
                _(
                    "No active direct debit mandate covers customer %(partner)s on %(date)s.",
                    partner=self.partner_id.display_name,
                    date=pay_date,
                ),
                action,
                _("Create Mandate"),
            )

    def _close_completed_one_off_mandates(self):
        today = fields.Date.context_today(self)
        for pay in self:
            if (
                pay.state in ("paid", "reconciled")
                and pay.mandate_id
                and pay.mandate_id.one_off
                and pay.mandate_id.state == "active"
            ):
                pay.mandate_id.sudo().write({"state": "closed", "end_date": today})

    def action_post(self):
        for pay in self:
            pay._validate_mandate_for_posting()
        res = super().action_post()
        self._close_completed_one_off_mandates()
        return res

    def write(self, vals):
        res = super().write(vals)
        if vals.get("state") in ("paid", "reconciled"):
            self._close_completed_one_off_mandates()
        return res


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    needs_mandate_of_type = fields.Char(
        compute="_compute_needs_mandate_of_type",
    )
    mandate_alert_status = fields.Selection(
        selection=[("ok", "Available"), ("missing", "Missing"), ("partial", "Partial")],
        compute="_compute_mandate_availability",
    )
    mandate_alert_text = fields.Char(
        compute="_compute_mandate_availability",
    )
    missing_mandate_partner_ids = fields.Many2many(
        comodel_name="res.partner",
        compute="_compute_mandate_availability",
    )
    mandate_currency_warning = fields.Char(
        compute="_compute_mandate_availability",
    )

    @api.depends("payment_type", "payment_method_code")
    def _compute_needs_mandate_of_type(self):
        mapping = self.env["account.payment.method"]._get_mandate_type_per_code()
        for wiz in self:
            if wiz.payment_type == "inbound" and wiz.payment_method_code in mapping:
                wiz.needs_mandate_of_type = mapping[wiz.payment_method_code]
            else:
                wiz.needs_mandate_of_type = False

    def _get_mandate_scheme_label(self):
        self.ensure_one()
        return "SEPA" if self.needs_mandate_of_type == "sepa" else _("Direct Debit")

    @api.depends("needs_mandate_of_type", "line_ids", "payment_date", "company_id", "currency_id")
    def _compute_mandate_availability(self):
        mandate_model = self.env["account.direct.debit.mandate"]
        for wiz in self:
            wiz.mandate_alert_status = False
            wiz.mandate_alert_text = False
            wiz.missing_mandate_partner_ids = False
            wiz.mandate_currency_warning = False
            if not wiz.needs_mandate_of_type or not wiz.line_ids:
                continue
            label = wiz._get_mandate_scheme_label()
            pay_date = wiz.payment_date or fields.Date.context_today(wiz)
            partners = wiz.line_ids.mapped("partner_id.commercial_partner_id")
            missing = self.env["res.partner"]
            for partner in partners:
                found = mandate_model._get_usable_mandate(
                    wiz.company_id, partner, pay_date, mandate_type=wiz.needs_mandate_of_type
                )
                if not found:
                    missing |= partner
            wiz.missing_mandate_partner_ids = missing
            if not missing:
                wiz.mandate_alert_status = "ok"
                wiz.mandate_alert_text = _(
                    "A valid %(label)s Mandate is active for this payment.",
                    label=label,
                )
            elif len(missing) == len(partners):
                wiz.mandate_alert_status = "missing"
                wiz.mandate_alert_text = _(
                    "No valid %(label)s Mandate was found for the selected customer on this date.",
                    label=label,
                )
            else:
                wiz.mandate_alert_status = "partial"
                wiz.mandate_alert_text = _(
                    "Some selected customers lack an active %(label)s Mandate and will be skipped.",
                    label=label,
                )

    def action_open_missing_mandate_partners(self):
        self.ensure_one()
        missing = self.missing_mandate_partner_ids
        if len(missing) == 1:
            return {
                "name": _("New Direct Debit Mandate"),
                "type": "ir.actions.act_window",
                "res_model": "account.direct.debit.mandate",
                "view_mode": "form",
                "views": [[False, "form"]],
                "context": {
                    "default_partner_id": missing.id,
                    "default_company_id": self.company_id.id,
                    "default_mandate_type": self.needs_mandate_of_type,
                },
            }
        return {
            "name": _("Customers Without Active Mandate"),
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "view_mode": "list,form",
            "domain": [("id", "in", missing.ids)],
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.needs_mandate_of_type:
            partner_id = vals.get("partner_id") or self.partner_id.id
            mandate = self.env["account.direct.debit.mandate"]._get_usable_mandate(
                self.company_id,
                partner_id,
                vals.get("date") or self.payment_date,
                mandate_type=self.needs_mandate_of_type,
            )
            if mandate:
                vals["mandate_id"] = mandate.id
                if mandate.partner_bank_id:
                    vals["return_partner_bank_id"] = mandate.partner_bank_id.id
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super()._create_payment_vals_from_batch(batch_result)
        if self.needs_mandate_of_type:
            partner_id = vals.get("partner_id")
            mandate = self.env["account.direct.debit.mandate"]._get_usable_mandate(
                self.company_id,
                partner_id,
                vals.get("date") or self.payment_date,
                mandate_type=self.needs_mandate_of_type,
            )
            if mandate:
                vals["mandate_id"] = mandate.id
                if mandate.partner_bank_id:
                    vals["return_partner_bank_id"] = mandate.partner_bank_id.id
        return vals

    def _create_payments(self):
        if self.needs_mandate_of_type:
            if self.mandate_alert_status == "missing":
                raise UserError(
                    _(
                        "Cannot create payment: no active direct debit mandate covers "
                        "%(partner)s on %(date)s.",
                        partner=", ".join(self.missing_mandate_partner_ids.mapped("display_name")),
                        date=self.payment_date,
                    )
                )
            if self.mandate_alert_status == "partial" and self.missing_mandate_partner_ids:
                skip_ids = set(self.missing_mandate_partner_ids.ids)
                valid_lines = self.line_ids.filtered(
                    lambda line: line.partner_id.commercial_partner_id.id not in skip_ids
                )
                if not valid_lines:
                    raise UserError(
                        _("None of the selected invoices have an active direct debit mandate.")
                    )
                self.line_ids = valid_lines
        return super()._create_payments()
