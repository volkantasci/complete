# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Partner, journal entry, payment, and payment-register extensions for direct debit mandates."""

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError

_CUSTOMER_MOVE_KINDS = ("out_invoice", "in_refund")
_CONFIRMED_STATES = frozenset({"paid", "reconciled"})
_AVAILABILITY_CHOICES = [("ok", "Available"), ("missing", "Missing"), ("partial", "Partial")]


def _new_mandate_form_action(partner_id, company_id, mandate_type, *, title=None):
    ctx = {
        "default_partner_id": partner_id,
        "default_company_id": company_id,
        "default_mandate_type": mandate_type,
    }
    payload = {
        "type": "ir.actions.act_window",
        "res_model": "account.direct.debit.mandate",
        "view_mode": "form",
        "views": [[False, "form"]],
        "context": ctx,
    }
    if title:
        payload["name"] = title
    return payload


def _lookup_required_mandate_kind(env, payment_type, method_code):
    code_map = env["account.payment.method"]._get_mandate_type_per_code()
    return code_map[method_code] if payment_type == "inbound" and method_code in code_map else False


def _attach_mandate_defaults(env, company, partner_id, ref_date, mandate_kind, target_vals):
    found = env["account.direct.debit.mandate"]._get_usable_mandate(
        company, partner_id, ref_date, mandate_type=mandate_kind
    )
    if found:
        target_vals["mandate_id"] = found.id
        if found.partner_bank_id:
            target_vals["return_partner_bank_id"] = found.partner_bank_id.id
    return target_vals


class ResPartner(models.Model):
    _inherit = "res.partner"

    mandate_ids = fields.One2many(
        "account.direct.debit.mandate", "partner_id", "Direct Debit Mandates"
    )
    mandate_count = fields.Integer("Mandate Count", compute="_compute_mandate_count")

    @api.depends("mandate_ids")
    def _compute_mandate_count(self) -> None:
        grouped = self.env["account.direct.debit.mandate"]._read_group(
            [("partner_id", "in", self.ids)], groupby=["partner_id"], aggregates=["__count"]
        )
        totals = {entity.id: qty for entity, qty in grouped}
        for rec in self:
            rec.mandate_count = totals.get(rec.id, 0)

    def action_open_mandates(self) -> dict:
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
    def _get_mandate_type_per_code(self) -> dict:
        return {}


class AccountMove(models.Model):
    _inherit = "account.move"

    has_usable_mandate = fields.Boolean(
        "Has Mandate", compute="_compute_has_usable_mandate", search="_search_has_usable_mandate"
    )

    def _compute_has_usable_mandate(self) -> None:
        mandate_api = self.env["account.direct.debit.mandate"]
        for doc in self:
            if doc.move_type not in _CUSTOMER_MOVE_KINDS or not doc.commercial_partner_id:
                doc.has_usable_mandate = False
                continue
            as_of = doc.invoice_date or doc.date or fields.Date.context_today(doc)
            doc.has_usable_mandate = bool(
                mandate_api._get_usable_mandate(
                    doc.company_id.id, doc.commercial_partner_id.id, as_of
                )
            )

    @api.model
    def _search_has_usable_mandate(self, operator, value):
        if operator not in ("=", "!="):
            raise UserError(_("Unsupported operator for Has Mandate filter."))
        expect_present = bool(value) if operator == "=" else not bool(value)
        hits = (
            self.search([("move_type", "in", _CUSTOMER_MOVE_KINDS)])
            .filtered("has_usable_mandate")
            .ids
        )
        return [("id", "in" if expect_present else "not in", hits)]


class AccountPayment(models.Model):
    _inherit = "account.payment"

    mandate_id = fields.Many2one(
        "account.direct.debit.mandate",
        "Originating mandate",
        index="btree_not_null",
        check_company=True,
        copy=False,
        help="Active direct debit authorization covering this collection.",
    )
    needs_mandate_of_type = fields.Char(
        compute="_compute_needs_mandate_of_type", string="Required Mandate Type"
    )

    @api.depends("payment_method_code", "payment_type")
    def _compute_needs_mandate_of_type(self) -> None:
        for rec in self:
            rec.needs_mandate_of_type = _lookup_required_mandate_kind(
                self.env, rec.payment_type, rec.payment_method_code
            )

    def _resolve_usable_mandate(self):
        self.ensure_one()
        if not self.needs_mandate_of_type or not self.partner_id:
            return self.env["account.direct.debit.mandate"]
        when = self.date or fields.Date.context_today(self)
        return self.env["account.direct.debit.mandate"]._get_usable_mandate(
            self.company_id, self.partner_id, when, mandate_type=self.needs_mandate_of_type
        )

    @api.onchange("company_id", "date", "partner_id", "payment_method_line_id")
    def _onchange_mandate_defaults(self):
        for rec in self:
            if not rec.needs_mandate_of_type:
                rec.mandate_id = False
                continue
            chosen = rec._resolve_usable_mandate()
            rec.mandate_id = chosen
            if chosen and chosen.partner_bank_id:
                rec.return_partner_bank_id = chosen.partner_bank_id

    def _validate_mandate_for_posting(self):
        self.ensure_one()
        kind = self.needs_mandate_of_type
        if not kind:
            return
        auth = self.mandate_id or self._resolve_usable_mandate()
        if auth and not self.mandate_id:
            self.mandate_id = auth
        if auth and auth.partner_bank_id and not self.return_partner_bank_id:
            self.return_partner_bank_id = auth.partner_bank_id
        when = self.date or fields.Date.context_today(self)
        covered = bool(
            auth
            and auth.state == "active"
            and auth.mandate_type == kind
            and auth.start_date <= when
            and (not auth.end_date or auth.end_date >= when)
        )
        if not covered:
            if not self.commercial_partner_id:
                raise UserError(
                    _(
                        "A customer is required to confirm a %(label)s payment "
                        "without an existing mandate.",
                        label=("SEPA" if kind == "sepa" else _("Direct Debit")),
                    )
                )
            cust_label = self.partner_id.display_name
            err = _(
                "No active direct debit mandate covers customer %(partner)s on %(date)s.",
                partner=cust_label,
                date=when,
            )
            raise RedirectWarning(
                err,
                _new_mandate_form_action(self.partner_id.id, self.company_id.id, kind),
                _("Create Mandate"),
            )

    def _close_completed_one_off_mandates(self):
        close_day = fields.Date.context_today(self)
        to_close = self.filtered(
            lambda r: (
                r.state in _CONFIRMED_STATES
                and r.mandate_id.one_off
                and r.mandate_id.state == "active"
            )
        ).mapped("mandate_id")
        if to_close:
            to_close.sudo().write({"state": "closed", "end_date": close_day})

    def action_post(self):
        for rec in self:
            rec._validate_mandate_for_posting()
        outcome = super().action_post()
        self._close_completed_one_off_mandates()
        return outcome

    def write(self, vals):
        outcome = super().write(vals)
        if vals.get("state") in _CONFIRMED_STATES:
            self._close_completed_one_off_mandates()
        return outcome


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    needs_mandate_of_type = fields.Char(
        compute="_compute_needs_mandate_of_type", string="Required Mandate Type"
    )
    mandate_alert_status = fields.Selection(
        _AVAILABILITY_CHOICES, compute="_compute_mandate_availability", string="Mandate Status"
    )
    mandate_alert_text = fields.Char(
        compute="_compute_mandate_availability", string="Mandate Notice"
    )
    missing_mandate_partner_ids = fields.Many2many(
        "res.partner", compute="_compute_mandate_availability", string="Uncovered Customers"
    )
    mandate_currency_warning = fields.Char(
        compute="_compute_mandate_availability", string="Currency Notice"
    )

    @api.depends("payment_method_code", "payment_type")
    def _compute_needs_mandate_of_type(self) -> None:
        for dlg in self:
            dlg.needs_mandate_of_type = _lookup_required_mandate_kind(
                self.env, dlg.payment_type, dlg.payment_method_code
            )

    def _get_mandate_scheme_label(self):
        self.ensure_one()
        return "SEPA" if self.needs_mandate_of_type == "sepa" else _("Direct Debit")

    @api.depends("company_id", "currency_id", "line_ids", "needs_mandate_of_type", "payment_date")
    def _compute_mandate_availability(self):
        mandate_api = self.env["account.direct.debit.mandate"]
        for dlg in self:
            dlg.update(
                {
                    "mandate_alert_status": False,
                    "mandate_alert_text": False,
                    "missing_mandate_partner_ids": False,
                    "mandate_currency_warning": False,
                }
            )
            if not dlg.needs_mandate_of_type or not dlg.line_ids:
                continue
            tag = dlg._get_mandate_scheme_label()
            when = dlg.payment_date or fields.Date.context_today(dlg)
            entities = dlg.line_ids.mapped("partner_id.commercial_partner_id")
            uncovered = self.env["res.partner"]
            for ent in entities:
                if not mandate_api._get_usable_mandate(
                    dlg.company_id, ent, when, mandate_type=dlg.needs_mandate_of_type
                ):
                    uncovered |= ent
            dlg.missing_mandate_partner_ids = uncovered
            if not uncovered:
                dlg.mandate_alert_status = "ok"
                dlg.mandate_alert_text = _(
                    "A valid %(label)s Mandate is active for this payment.", label=tag
                )
            elif len(uncovered) == len(entities):
                dlg.mandate_alert_status = "missing"
                dlg.mandate_alert_text = _(
                    "No valid %(label)s Mandate was found for the selected customer on this date.",
                    label=tag,
                )
            else:
                dlg.mandate_alert_status = "partial"
                dlg.mandate_alert_text = _(
                    "Some selected customers lack an active %(label)s Mandate and will be skipped.",
                    label=tag,
                )

    def action_open_missing_mandate_partners(self):
        self.ensure_one()
        uncovered = self.missing_mandate_partner_ids
        if len(uncovered) == 1:
            return _new_mandate_form_action(
                uncovered.id,
                self.company_id.id,
                self.needs_mandate_of_type,
                title=_("New Direct Debit Mandate"),
            )
        return {
            "name": _("Customers Without Active Mandate"),
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "view_mode": "list,form",
            "domain": [("id", "in", uncovered.ids)],
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.needs_mandate_of_type:
            _attach_mandate_defaults(
                self.env,
                self.company_id,
                vals.get("partner_id") or self.partner_id.id,
                vals.get("date") or self.payment_date,
                self.needs_mandate_of_type,
                vals,
            )
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super()._create_payment_vals_from_batch(batch_result)
        if self.needs_mandate_of_type:
            _attach_mandate_defaults(
                self.env,
                self.company_id,
                vals.get("partner_id"),
                vals.get("date") or self.payment_date,
                self.needs_mandate_of_type,
                vals,
            )
        return vals

    def _create_payments(self):
        if self.needs_mandate_of_type:
            if self.mandate_alert_status == "missing":
                names = ", ".join(self.missing_mandate_partner_ids.mapped("display_name"))
                raise UserError(
                    _(
                        "Cannot create payment: no active direct debit mandate covers "
                        "%(partner)s on %(date)s.",
                        partner=names,
                        date=self.payment_date,
                    )
                )
            if self.mandate_alert_status == "partial" and self.missing_mandate_partner_ids:
                excluded = set(self.missing_mandate_partner_ids.ids)
                kept = self.line_ids.filtered(
                    lambda ln: ln.partner_id.commercial_partner_id.id not in excluded
                )
                if not kept:
                    raise UserError(
                        _("None of the selected invoices have an active direct debit mandate.")
                    )
                self.line_ids = kept
        created = super()._create_payments()
        return created
