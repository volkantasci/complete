# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import secrets

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models

RES_PARTNER_MODEL = "res.partner"


class ResPartner(models.Model):
    _inherit = "res.partner"

    equity_access_token = fields.Char(
        string="Equity Access Token",
        groups=fields.NO_ACCESS,
        copy=False,
        index=True,
    )
    equity_transaction_ids = fields.One2many(
        "equity.transaction",
        "partner_id",
        string="Equity Transactions",
    )
    equity_transaction_count = fields.Integer(
        string="Equity Transactions",
        compute="_compute_equity_relation_counts",
    )
    equity_currency_id = fields.Many2one(
        "res.currency",
        string="Equity Currency",
        default=lambda self: self.env.company.currency_id,
    )
    equity_shareholders_count = fields.Integer(
        string="Shareholders",
        compute="_compute_equity_relation_counts",
    )
    equity_valuation_ids = fields.One2many(
        "equity.valuation",
        "partner_id",
        string="Equity Valuations",
    )
    equity_last_valuation = fields.Char(
        string="Last Valuation",
        compute="_compute_equity_last_valuation",
    )
    equity_kanban_dashboard_graph = fields.Text(
        string="Equity Dashboard Graph",
        compute="_compute_equity_kanban_dashboard_graph",
    )
    equity_legal_form = fields.Char(string="Legal Form",)
    equity_formation_date = fields.Date(string="Formation Date",)
    birth_date = fields.Date(string="Birth Date")
    ubo_birth_place = fields.Char(string="Birth Place",)
    ubo_national_identifier = fields.Char(string="National Identifier")
    ubo_pep = fields.Boolean(string="PEP")
    ubo_owner_ids = fields.One2many(
        "equity.ubo",
        "partner_id",
        string="Beneficial Owners",
    )
    ubo_owned_company_ids = fields.One2many(
        "equity.ubo",
        "holder_id",
        string="Holdings",
    )

    def _get_equity_currency(self):
        self.ensure_one()
        return (
            self.equity_currency_id
            or self.company_id.currency_id
            or self.env.company.currency_id
        )

    def _format_equity_compact_amount(self, amount):
        self.ensure_one()
        currency = self._get_equity_currency()
        symbol = currency.symbol or ""
        amount = float(amount or 0.0)
        absolute = abs(amount)
        if absolute >= 1_000_000:
            text = f"{amount / 1_000_000:.1f}M"
        elif absolute >= 1_000:
            text = f"{amount / 1_000:.1f}K"
        else:
            text = f"{amount:,.2f}"
        if currency.position == "after":
            return f"{text} {symbol}".strip()
        return f"{symbol}{text}".strip()

    @api.depends("equity_transaction_ids", "equity_valuation_ids")
    def _compute_equity_relation_counts(self):
        CapTable = self.env["equity.cap.table"]
        for partner in self:
            partner.equity_transaction_count = len(partner.equity_transaction_ids)
            rows = CapTable.sudo().search([("partner_id", "=", partner.id)])
            holder_ids = {
                row.holder_id.id
                for row in rows
                if row.holder_id and row.securities > 0
            }
            partner.equity_shareholders_count = len(holder_ids)

    @api.depends("equity_valuation_ids.date", "equity_valuation_ids.valuation")
    def _compute_equity_last_valuation(self) -> None:
        for partner in self:
            valuation = partner.equity_valuation_ids.sorted(
                lambda record: (record.date or fields.Date.today(), record.id),
                reverse=True,
            )[:1]
            if valuation:
                partner.equity_last_valuation = partner._format_equity_compact_amount(
                    valuation.valuation
                )
            else:
                partner.equity_last_valuation = partner._format_equity_compact_amount(0.0)

    @api.depends("equity_valuation_ids.date", "equity_valuation_ids.valuation")
    def _compute_equity_kanban_dashboard_graph(self) -> None:
        today = fields.Date.context_today(self)
        labels = [today - relativedelta(months=11 - index) for index in range(12)]
        Valuation = self.env["equity.valuation"]
        for partner in self:
            latest = Valuation.search(
                [("partner_id", "=", partner.id), ("date", "<=", today)],
                order="date DESC, id DESC",
                limit=1,
            )
            points = []
            if latest:
                for point_date in labels:
                    value = Valuation.search(
                        [
                            ("partner_id", "=", partner.id),
                            ("date", "<=", point_date),
                        ],
                        order="date DESC, id DESC",
                        limit=1,
                    )
                    points.append(
                        {
                            "x": point_date.strftime("%b %y"),
                            "y": value.valuation if value else 0.0,
                            "name": point_date.strftime("%B %Y"),
                        }
                    )
                is_sample = False
            else:
                sample_values = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                for index, point_date in enumerate(labels[-len(sample_values):]):
                    points.append(
                        {
                            "x": point_date.strftime("%b %y"),
                            "y": sample_values[index],
                            "name": point_date.strftime("%B %Y"),
                        }
                    )
                is_sample = True
            partner.equity_kanban_dashboard_graph = json.dumps(
                [
                    {
                        "values": points,
                        "title": _("Valuation"),
                        "key": _("Valuation"),
                        "area": True,
                        "color": "#714B67",
                        "is_sample_data": is_sample,
                    }
                ]
            )

    def open_equity_dashboard(self) -> dict:
        partners = self.env["res.partner"].search(
            [("is_company", "=", True), ("equity_transaction_ids", "!=", False)]
        )
        if len(partners) > 1:
            view = self.env.ref("equity.view_partner_equity_kanban", raise_if_not_found=False)
            views = [(view.id if view else False, "kanban"), (False, "list"), (False, "form")]
            return {
                "type": "ir.actions.act_window",
                "name": _("Equity Dashboard"),
                "res_model": "res.partner",
                "view_mode": "kanban,list,form",
                "views": views,
                "domain": [("is_company", "=", True), ("equity_transaction_ids", "!=", False)],
                "context": {"create": False},
            }
        action = {
            "type": "ir.actions.client",
            "tag": "equity.CapTable",
            "name": _("Cap Table"),
        }
        if len(partners) == 1:
            action["context"] = {"default_partner_id": partners.id}
        return action

    def action_open_cap_table(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "equity.CapTable",
            "name": _("Cap Table"),
            "context": {"default_partner_id": self.id},
        }

    def action_open_valuation_list(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Valuations"),
            "res_model": "equity.valuation",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }

    def action_open_transaction_list(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Equity Transactions"),
            "res_model": "equity.transaction",
            "view_mode": "list,kanban,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }

    def _equity_ensure_token(self) -> str:
        self.ensure_one()
        token = self.sudo().equity_access_token
        if not token:
            token = secrets.token_urlsafe(32)
            self.sudo().write({"equity_access_token": token})
        return token

    def _get_equity_url_params(self) -> dict:
        self.ensure_one()
        return {"access_token": self._equity_ensure_token()}

    def _equity_has_open_ubo_activity(self):
        self.ensure_one()
        activity_type = self.env.ref(
            "equity.equity_ubo_form_mail_activity", raise_if_not_found=False
        )
        if not activity_type:
            return False
        return bool(
            self.env["mail.activity"]
            .sudo()
            .search_count(
                [
                    ("res_model", "=", RES_PARTNER_MODEL),
                    ("res_id", "=", self.id),
                    ("activity_type_id", "=", activity_type.id),
                ],
                limit=1,
            )
        )

    def _can_fill_ubo_portal_form(self) -> bool:
        self.ensure_one()
        return self._equity_has_open_ubo_activity()

    def _ubo_portal_form_filled(self, rep_name, rep_position) -> bool:
        self.ensure_one()
        return bool(
            (rep_name or "").strip()
            and (rep_position or "").strip()
            and self._can_fill_ubo_portal_form()
        )

    def _get_ubo_contact_details(self) -> dict:
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "legal_form": self.equity_legal_form or "",
            "formation_date": (
                self.equity_formation_date.isoformat() if self.equity_formation_date else ""
            ),
            "email": self.email or "",
            "phone": self.phone or "",
            "street": self.street or "",
            "street2": self.street2 or "",
            "city": self.city or "",
            "zip": self.zip or "",
            "state": self.state_id.name if self.state_id else "",
            "country": self.country_id.name if self.country_id else "",
            "vat": self.vat or "",
        }

    def _message_post_after_hook(self, message):
        return super()._message_post_after_hook(message)

    def _get_ubo_report_filename(self) -> str:
        return "UBO_report.pdf"

    def action_partner_equity_send(self, linked_transaction=None) -> dict:
        self.ensure_one()
        transaction = linked_transaction
        if not transaction:
            transaction = self.env["equity.transaction"].sudo().search(
                [
                    "|",
                    "|",
                    ("partner_id", "=", self.id),
                    ("subscriber_id", "=", self.id),
                    ("seller_id", "=", self.id),
                ],
                order="date DESC, id DESC",
                limit=1,
            )
        token = self._equity_ensure_token()
        company = transaction.partner_id if transaction else self
        if transaction:
            model = "equity.transaction"
            res_ids = str([transaction.id])
            template = self.env.ref("equity.equity_shareholder_email_template")
            button_url = f"/my/equity/{company.id}?access_token={token}"
        else:
            model = "res.partner"
            res_ids = str([self.id])
            template = self.env["mail.template"]
            button_url = f"/my/equity?access_token={token}"
        return {
            "type": "ir.actions.act_window",
            "name": _("Send Equity Invitation"),
            "res_model": "equity.mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model": model,
                "default_res_ids": res_ids,
                "default_template_id": template.id if template else False,
                "default_equity_button_text": _("Open Equity Portal"),
                "default_equity_button_url": button_url,
            },
        }

    def action_partner_ubo_send(self) -> dict:
        self.ensure_one()
        token = self._equity_ensure_token()
        activity_type = self.env.ref("equity.equity_ubo_form_mail_activity")
        deadline = fields.Date.context_today(self) + relativedelta(days=7)
        MailActivity = self.env["mail.activity"].sudo()
        activities = MailActivity.search(
            [
                ("res_model", "=", RES_PARTNER_MODEL),
                ("res_id", "=", self.id),
                ("activity_type_id", "=", activity_type.id),
            ]
        )
        if activities:
            activities.write({"date_deadline": deadline})
        else:
            MailActivity.create(
                {
                    "res_model_id": self.env["ir.model"]._get_id(RES_PARTNER_MODEL),
                    "res_id": self.id,
                    "activity_type_id": activity_type.id,
                    "date_deadline": deadline,
                    "summary": _("Upload UBO Form"),
                    "note": _(
                        "Complete the beneficial ownership disclosure form using the "
                        "tokenized link sent to the company contact."
                    ),
                }
            )
        template = self.env.ref("equity.equity_ubo_form_email_template")
        return {
            "type": "ir.actions.act_window",
            "name": _("Request UBO Form"),
            "res_model": "equity.mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model": "res.partner",
                "default_res_ids": str([self.id]),
                "default_template_id": template.id,
                "default_equity_button_text": _("Open UBO Form"),
                "default_equity_button_url": (
                    f"/my/ubo?partner_id={self.id}&access_token={token}"
                ),
            },
        }
