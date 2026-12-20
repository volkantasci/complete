# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class EquityTransaction(models.Model,):
    _name = "equity.transaction"
    _description = (
        "Equity Transaction"
    )
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="partner_id.company_id",
        store=True,
        readonly=True,
    )
    transaction_type = fields.Selection(selection=[
        ("issuance", "Issuance"),
        ("transfer", "Transfer"),
        ("exercise", "Option Exercise"),
        ("cancellation", "Cancellation"),
    ], string="Transaction Type", default="issuance", required=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Company",
        domain="[('is_company', '=', True)]",
        default=lambda self: self.env.company.partner_id.id,
        required=True,
        index=True,
    )
    equity_currency_id = fields.Many2one(
        "res.currency",
        string="Equity Currency",
        related="partner_id.equity_currency_id",
        readonly=False,
        store=True,
    )
    can_change_currency = fields.Boolean(
        string="Can Change Currency",
        compute="_compute_can_change_currency",
    )
    date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
        required=True,
    )
    expiration_date = fields.Date(
        string="Expiration Date",
        compute="_compute_expiration_date",
        store=True,
        readonly=False,
        tracking=True,
    )
    expiration_diff = fields.Text(
        string="Expiration",
        compute="_compute_expiration_diff",
    )
    securities = fields.Float(
        string="Securities",
        required=True,
        tracking=True,
    )
    security_class_id = fields.Many2one(
        "equity.security.class",
        string="Security Class",
        required=True,
        index=True,
    )
    securities_type = fields.Selection(
        related="security_class_id.class_type",
        string="Type",
        readonly=True,
    )
    destination_class_id = fields.Many2one(
        "equity.security.class",
        string="Destination Class",
        domain="[('class_type', '=', 'shares')]",
        tracking=True,
    )
    invalid_securities_error = fields.Text(
        string="Validation Error",
        compute="_compute_invalid_securities_error",
    )
    security_price = fields.Float(string="Price per Security",
                                  digits=0, compute="_compute_security_price",
                                  store=True, readonly=False, tracking=True)
    transfer_amount = fields.Monetary(string="Total",
                                      currency_field="equity_currency_id",
                                      compute="_compute_transfer_amount",
                                      inverse="_inverse_transfer_amount", store=True)
    notes = fields.Text(string="Notes",)
    seller_id = fields.Many2one(
        "res.partner",
        string="Seller",
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        tracking=True,
    )
    subscriber_id = fields.Many2one("res.partner",
                                    string="Subscriber",
                                    domain=(
                                        "['|', ('company_id', '=', False), "
                                        "('company_id', '=', company_id)]"
                                    ),
                                    tracking=True)
    subscriber_id_placeholder = fields.Char(
        string="Subscriber Placeholder",
        compute="_compute_party_names",
    )
    seller_name = fields.Char(string="Seller Name", compute="_compute_party_names")
    subscriber_name = fields.Char(string="Subscriber Name", compute="_compute_party_names")
    attachment_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Attachments",
        domain=[("res_model", "=", "equity.transaction")],
    )
    attachment_number = fields.Integer(
        string="Number of Attachments",
        compute="_compute_attachment_number",
    )

    @api.depends("transaction_type", "securities", "security_class_id")
    def _compute_display_name(self) -> None:
        labels = dict(self._fields["transaction_type"].selection)
        for transaction in self:
            parts = [
                labels.get(transaction.transaction_type, transaction.transaction_type or ""),
                f"{transaction.securities or 0.0:.2f}",
                transaction.security_class_id.name or "",
            ]
            transaction.display_name = " ".join(part for part in parts if part).strip()

    @api.depends("partner_id")
    def _compute_can_change_currency(self) -> None:
        for transaction in self:
            if not transaction.partner_id:
                transaction.can_change_currency = True
                continue
            domain = [("partner_id", "=", transaction.partner_id.id)]
            if transaction._origin.id:
                domain.append(("id", "!=", transaction._origin.id))
            transaction.can_change_currency = (
                self.env["equity.transaction"].sudo().search_count(domain, limit=1) == 0
            )

    @api.depends("date", "security_class_id.class_type", "transaction_type")
    def _compute_expiration_date(self):
        for transaction in self:
            if (
                transaction.date
                and transaction.transaction_type == "issuance"
                and transaction.security_class_id.class_type == "options"
            ):
                issue_date = transaction.date
                transaction.expiration_date = issue_date + relativedelta(years=3)
            elif not transaction.expiration_date:
                transaction.expiration_date = False

    @api.depends("expiration_date", "security_class_id.class_type")
    def _compute_expiration_diff(self) -> None:
        today = fields.Date.context_today(self)
        for transaction in self:
            if not transaction.expiration_date:
                transaction.expiration_diff = False
                continue
            if transaction.expiration_date < today:
                transaction.expiration_diff = _("Expired")
                continue
            delta = relativedelta(transaction.expiration_date, today)
            if delta.years:
                transaction.expiration_diff = _("%(count)s year(s) remaining", count=delta.years)
            elif delta.months:
                transaction.expiration_diff = _("%(count)s month(s) remaining", count=delta.months)
            else:
                transaction.expiration_diff = _(
                    "%(count)s day(s) remaining", count=max(delta.days, 0)
                )

    @api.depends("partner_id", "date", "security_class_id", "transaction_type")
    def _compute_security_price(self) -> None:
        Transaction = self.env["equity.transaction"].sudo()
        for transaction in self:
            if transaction._origin.id:
                transaction.security_price = transaction.security_price or 0.0
                continue
            price = 0.0
            if transaction.partner_id and transaction.security_class_id:
                domain = [
                    ("partner_id", "=", transaction.partner_id.id),
                    ("security_class_id", "=", transaction.security_class_id.id),
                ]
                if transaction.date:
                    domain.append(("date", "<=", transaction.date))
                prior = Transaction.search(domain, order="date DESC, id DESC", limit=1)
                if not prior and transaction.partner_id:
                    prior = Transaction.search(
                        [("partner_id", "=", transaction.partner_id.id)],
                        order="date DESC, id DESC",
                        limit=1,
                    )
                price = prior.security_price if prior else 0.0
            transaction.security_price = price

    @api.depends("securities", "security_price")
    def _compute_transfer_amount(self) -> None:
        for transaction in self:
            transaction.transfer_amount = (transaction.securities or 0.0) * (
                transaction.security_price or 0.0
            )

    def _inverse_transfer_amount(self):
        for transaction in self:
            if transaction.securities:
                ratio = transaction.transfer_amount / transaction.securities
                transaction.security_price = ratio
            else:
                transaction.security_price = 0.0

    @api.depends("subscriber_id", "seller_id", "securities_type")
    def _compute_party_names(self):
        for transaction in self:
            transaction.seller_name = transaction.seller_id.name or False
            if transaction.subscriber_id:
                transaction.subscriber_name = transaction.subscriber_id.name
            elif transaction.securities_type == "options":
                transaction.subscriber_name = _("Option Pool")
            else:
                transaction.subscriber_name = False
            transaction.subscriber_id_placeholder = (
                _("Option Pool") if transaction.securities_type == "options" else False
            )

    @api.depends("attachment_ids")
    def _compute_attachment_number(self):
        for transaction in self:
            transaction.attachment_number = len(transaction.attachment_ids)

    @api.depends(
        "transaction_type",
        "securities",
        "partner_id",
        "date",
        "security_class_id",
        "destination_class_id",
        "seller_id",
        "subscriber_id",
    )
    def _compute_invalid_securities_error(self) -> None:
        CapTable = self.env["equity.cap.table"].sudo()
        for transaction in self:
            error = False
            if transaction.securities and transaction.securities > 0:
                holder = transaction.subscriber_id
                if transaction.transaction_type == "transfer":
                    holder = transaction.seller_id
                if (
                    transaction.transaction_type in ("transfer", "exercise", "cancellation")
                    and holder
                    and transaction.partner_id
                    and transaction.security_class_id
                ):
                    context = {
                        "current_date": transaction.date or fields.Date.context_today(self),
                        "current_transaction_id": transaction._origin.id or 0,
                    }
                    rows = CapTable.with_context(**context).search(
                        [
                            ("partner_id", "=", transaction.partner_id.id),
                            ("holder_id", "=", holder.id),
                            ("security_class_id", "=", transaction.security_class_id.id),
                        ]
                    )
                    available = sum(rows.mapped("securities"))
                    if available < transaction.securities:
                        error = _(
                            "Only %(available)s securities of this class are available "
                            "for %(holder)s; %(requested)s were requested.",
                            available=available,
                            holder=holder.name,
                            requested=transaction.securities,
                        )
            transaction.invalid_securities_error = error

    @api.constrains("securities")
    def _check_positive_securities(self):
        for transaction in self:
            if not (transaction.securities > 0):
                raise ValidationError(_("The number of securities must be greater than zero."))

    @api.constrains("partner_id", "seller_id", "subscriber_id")
    def _check_seller_subscriber_company(self) -> None:
        for transaction in self:
            company = transaction.partner_id.company_id
            if not company:
                continue
            for party in (transaction.seller_id, transaction.subscriber_id):
                if not party or not party.company_id:
                    continue
                party_company = party.company_id
                if party_company == company:
                    continue
                if party_company.parent_path.startswith(company.parent_path):
                    continue
                if company.parent_path.startswith(party_company.parent_path):
                    continue
                raise ValidationError(
                    _(
                        "%(party)s belongs to a company outside the scope of %(company)s.",
                        party=party.display_name,
                        company=transaction.partner_id.display_name,
                    )
                )

    @api.constrains(
        "transaction_type",
        "security_class_id",
        "destination_class_id",
        "seller_id",
        "subscriber_id",
        "securities",
    )
    def _check_seller_and_subscriber(self) -> None:
        for transaction in self:
            if not (transaction.securities > 0):
                raise ValidationError(_("The number of securities must be greater than zero."))
            if transaction.transaction_type == "transfer":
                if not transaction.seller_id or not transaction.subscriber_id:
                    raise ValidationError(
                        _("A transfer requires both a seller and a subscriber.")
                    )
                if transaction.seller_id == transaction.subscriber_id:
                    raise ValidationError(
                        _("The seller and the subscriber of a transfer must be different.")
                    )
            else:
                if transaction.seller_id:
                    raise ValidationError(
                        _("A seller can only be recorded on a transfer transaction.")
                    )
            if transaction.transaction_type == "exercise" and not transaction.subscriber_id:
                raise ValidationError(_("An option exercise requires a subscriber."))
            if transaction.transaction_type == "cancellation" and not transaction.subscriber_id:
                raise ValidationError(_("A cancellation requires a subscriber."))
            if (
                transaction.security_class_id.class_type == "shares"
                and not transaction.subscriber_id
            ):
                raise ValidationError(
                    _("A share transaction requires a subscriber. Use an options class "
                      "without a subscriber to represent an unallocated option pool.")
                )

    @api.constrains("transaction_type", "security_class_id", "destination_class_id")
    def _check_transaction_type(self) -> None:
        for transaction in self:
            security_class = transaction.security_class_id
            if transaction.transaction_type == "exercise":
                if security_class.class_type != "options":
                    raise ValidationError(
                        _("Options can only be exercised from an options security class.")
                    )
                if not transaction.destination_class_id:
                    raise ValidationError(
                        _("An option exercise requires a destination share class.")
                    )
                if transaction.destination_class_id.class_type != "shares":
                    raise ValidationError(
                        _("Options must be exercised into a share security class.")
                    )
            elif transaction.destination_class_id:
                raise ValidationError(
                    _("A destination class can only be set on an option exercise.")
                )

    @api.constrains(
        "transaction_type",
        "securities",
        "partner_id",
        "date",
        "security_class_id",
        "destination_class_id",
        "seller_id",
        "subscriber_id",
    )
    def _check_invalid_securities_error(self) -> None:
        for transaction in self:
            if transaction.invalid_securities_error:
                raise ValidationError(transaction.invalid_securities_error)

    @api.onchange("transaction_type")
    def _onchange_transaction_type(self) -> None:
        if self.transaction_type != "transfer":
            self.seller_id = False
        else:
            self.destination_class_id = False
        if self.transaction_type != "exercise":
            self.destination_class_id = False

    @api.model_create_multi
    def create(self, vals_list):
        Partner = self.env["res.partner"].sudo()
        for vals in vals_list:
            partner_id = vals.get("partner_id")
            currency_id = vals.get("equity_currency_id")
            if partner_id and currency_id:
                existing = self.env["equity.transaction"].sudo().search_count(
                    [("partner_id", "=", partner_id)]
                )
                if existing:
                    partner_currency = Partner.browse(partner_id).equity_currency_id
                    if partner_currency.id != currency_id:
                        raise ValidationError(
                            _(
                                "All transactions for a company must use the same equity "
                                "currency."
                            )
                        )
        records = super().create(vals_list)
        for transaction in records:
            partner = transaction.partner_id.sudo()
            if not partner.equity_currency_id:
                partner.equity_currency_id = (
                    transaction.company_id.currency_id or self.env.company.currency_id
                )
        self.env["equity.cap.table"].invalidate_model()
        return records

    def write(self, vals):
        if "equity_currency_id" in vals:
            for transaction in self:
                currency_id = vals["equity_currency_id"]
                current_currency_id = transaction.equity_currency_id.id
                if currency_id != current_currency_id and not transaction.can_change_currency:
                    raise ValidationError(
                        _(
                            "The equity currency of a company is locked once it has more "
                            "than one transaction."
                        )
                    )
        records = super().write(vals)
        self.env["equity.cap.table"].invalidate_model()
        return records

    def action_transaction_send(self) -> dict:
        self.ensure_one()
        recipient = self.subscriber_id or self.seller_id or self.partner_id
        return recipient.action_partner_equity_send(linked_transaction=self)

    def action_upload_files(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Supporting Documents"),
            "res_model": "ir.attachment",
            "view_mode": "list,form",
            "target": "current",
            "domain": [
                ("res_model", "=", "equity.transaction"),
                ("res_id", "=", self.id),
            ],
            "context": {
                "default_res_model": "equity.transaction",
                "default_res_id": self.id,
            },
        }

    def action_create_valuation(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("New Valuation"),
            "res_model": "equity.valuation",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_partner_id": self.partner_id.id,
                "default_date": self.date,
                "default_event": "transaction",
                "default_equity_currency_id": self.equity_currency_id.id,
            },
        }
