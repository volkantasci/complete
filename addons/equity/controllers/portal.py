# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from dateutil.relativedelta import relativedelta
from odoo import fields, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request
from odoo.tools import consteq
from werkzeug import urls


class PortalEquity(CustomerPortal,):
    def _prepare_portal_counter_values(self, counter):
        if counter == "transaction_count":
            return (
                "equity.transaction",
                self._equity_own_transaction_domain(),
                "read",
            )
        return super()._prepare_portal_counter_values(counter)

    def _equity_own_transaction_domain(self, partner=None):
        partner = partner or request.env.user.partner_id
        return [
            "|",
            ("seller_id", "=", partner.id),
            ("subscriber_id", "=", partner.id),
        ]

    def _equity_parse_access(self, partner_id=None, access_token=None):
        token = access_token or ""
        if not token:
            return request.env["res.partner"], ""
        if "$" in token:
            left, _separator, right = token.partition("$")
            if left.isdigit():
                partner_id = partner_id or int(left)
                token = right
        Partner = request.env["res.partner"].sudo()
        if partner_id:
            candidate = Partner.browse(int(partner_id)).exists()
            if (
                candidate
                and candidate.equity_access_token
                and consteq(candidate.equity_access_token, token)
            ):
                return candidate, token
            return Partner, ""
        candidate = Partner.search([("equity_access_token", "=", token)], limit=1)
        if (
            candidate
            and candidate.equity_access_token
            and consteq(candidate.equity_access_token, token)
        ):
            return candidate, token
        return Partner, ""

    def _equity_resolve_equity_token(self, company, access_token):
        if not access_token:
            return request.env["res.partner"], ""
        token = access_token
        if "$" in token:
            left, _separator, right = token.partition("$")
            if left.isdigit():
                token = right
        if company.equity_access_token and consteq(company.equity_access_token, token):
            return company, token
        Partner = request.env["res.partner"].sudo()
        candidate = Partner.search([("equity_access_token", "=", token)], limit=1)
        if (
            candidate
            and candidate.equity_access_token
            and consteq(candidate.equity_access_token, token)
            and (candidate == company or self._equity_partner_holds(candidate, company))
        ):
            return candidate, token
        return Partner, ""

    def _equity_partner_holds(self, partner, company):
        if not partner or not company:
            return False
        return bool(
            request.env["equity.transaction"]
            .sudo()
            .search_count(
                [
                    ("partner_id", "=", company.id),
                    "|",
                    ("seller_id", "=", partner.id),
                    ("subscriber_id", "=", partner.id),
                ],
                limit=1,
            )
        )

    def _equity_internal_can_access_company(self, company):
        if not request.env.user.has_group("equity.group_equity_viewer"):
            return False
        company_record = company.company_id
        if not company_record:
            return True
        allowed_ids = request.env.user.company_ids.ids
        if company_record.id in allowed_ids:
            return True
        return any(
            company_record.parent_path.startswith(allowed.parent_path)
            for allowed in request.env.user.company_ids
        )

    def _equity_currency(self, company):
        return company.sudo()._get_equity_currency()

    def _equity_format_amount(self, amount, currency):
        symbol = currency.symbol or ""
        amount = float(amount or 0.0)
        sign = "-" if amount < 0 else ""
        text = f"{abs(amount):,.2f}"
        if currency.position == "after":
            return f"{sign}{text} {symbol}".strip()
        return f"{sign}{symbol}{text}".strip()

    def _equity_snapshot(self, company, viewer, point_date=None):
        CapTable = request.env["equity.cap.table"].sudo()
        if point_date:
            data = CapTable.with_context(current_date=point_date).get_cap_table_data(
                [company.id]
            )
        else:
            data = CapTable.get_cap_table_data([company.id])
        snapshot_data = data.get(company.id, {})
        holder_row = None
        if viewer:
            for holder in snapshot_data.get("holders", []):
                if holder.get("holder_id") == viewer.id:
                    holder_row = holder
                    break
        currency = self._equity_currency(company)
        return {
            "data": snapshot_data,
            "currency": currency,
            "holder_row": holder_row,
            "total_valuation": snapshot_data.get("latest_valuation", 0.0),
            "your_valuation": holder_row.get("valuation", 0.0) if holder_row else 0.0,
            "ownership": holder_row.get("ownership", 0.0) if holder_row else 0.0,
            "voting_rights": (
                holder_row.get("voting_rights", 0.0) if holder_row else 0.0
            ),
        }

    def _equity_ledger_rows(self, company, viewer):
        currency = self._equity_currency(company)
        transactions = (
            request.env["equity.transaction"]
            .sudo()
            .search([("partner_id", "=", company.id)], order="date ASC, id ASC")
        )
        event_labels = dict(
            request.env["equity.transaction"]._fields["transaction_type"].selection
        )
        rows = []
        for transaction in transactions:
            legs = []
            if viewer:
                if transaction.transaction_type == "issuance":
                    if transaction.subscriber_id == viewer:
                        legs.append(
                            (
                                transaction.securities,
                                transaction.security_class_id,
                                -transaction.transfer_amount,
                            )
                        )
                elif transaction.transaction_type == "transfer":
                    if transaction.seller_id == viewer:
                        legs.append(
                            (
                                -transaction.securities,
                                transaction.security_class_id,
                                transaction.transfer_amount,
                            )
                        )
                    if transaction.subscriber_id == viewer:
                        legs.append(
                            (
                                transaction.securities,
                                transaction.security_class_id,
                                -transaction.transfer_amount,
                            )
                        )
                elif transaction.transaction_type == "cancellation":
                    if transaction.subscriber_id == viewer:
                        legs.append(
                            (-transaction.securities, transaction.security_class_id, 0.0)
                        )
                elif transaction.transaction_type == "exercise":
                    if transaction.subscriber_id == viewer:
                        legs.append(
                            (-transaction.securities, transaction.security_class_id, 0.0)
                        )
                        if transaction.destination_class_id:
                            legs.append(
                                (
                                    transaction.securities,
                                    transaction.destination_class_id,
                                    -transaction.transfer_amount,
                                )
                            )
            else:
                if transaction.transaction_type == "transfer":
                    if transaction.seller_id:
                        legs.append(
                            (
                                -transaction.securities,
                                transaction.security_class_id,
                                transaction.transfer_amount,
                            )
                        )
                    if transaction.subscriber_id:
                        legs.append(
                            (
                                transaction.securities,
                                transaction.security_class_id,
                                -transaction.transfer_amount,
                            )
                        )
                elif transaction.transaction_type == "exercise":
                    legs.append(
                        (-transaction.securities, transaction.security_class_id, 0.0)
                    )
                    if transaction.destination_class_id:
                        legs.append(
                            (
                                transaction.securities,
                                transaction.destination_class_id,
                                -transaction.transfer_amount,
                            )
                        )
                elif transaction.transaction_type == "cancellation":
                    legs.append(
                        (-transaction.securities, transaction.security_class_id, 0.0)
                    )
                else:
                    legs.append(
                        (
                            transaction.securities,
                            transaction.security_class_id,
                            -transaction.transfer_amount,
                        )
                    )
            for securities, security_class, transaction_price in legs:
                rows.append(
                    {
                        "date": transaction.date,
                        "date_label": (
                            transaction.date.strftime("%m/%d/%Y")
                            if transaction.date
                            else ""
                        ),
                        "expiration_date_label": (
                            transaction.expiration_date.strftime("%m/%d/%Y")
                            if transaction.expiration_date
                            else ""
                        ),
                        "event_label": event_labels.get(
                            transaction.transaction_type, transaction.transaction_type
                        ),
                        "transaction_type": transaction.transaction_type,
                        "class_name": security_class.name if security_class else "",
                        "securities": securities,
                        "securities_label": f"{securities:,.2f}",
                        "securities_class": "text-success" if securities >= 0 else "text-danger",
                        "security_price_label": self._equity_format_amount(
                            transaction.security_price, currency
                        ),
                        "transaction_price": transaction_price,
                        "transaction_price_label": self._equity_format_amount(
                            transaction_price, currency
                        ),
                        "transaction_price_class": (
                            "text-success"
                            if transaction_price >= 0
                            else "text-danger"
                        ),
                    }
                )
        total_securities = sum(row["securities"] for row in rows)
        total_transaction_price = sum(row["transaction_price"] for row in rows)
        return {
            "rows": rows,
            "total_securities": total_securities,
            "total_securities_label": f"{total_securities:,.2f}",
            "total_transaction_price": total_transaction_price,
            "total_transaction_price_label": self._equity_format_amount(
                total_transaction_price, currency
            ),
        }

    def _equity_company_cards(self, companies, viewer):
        cards = []
        for company in companies:
            snapshot = self._equity_snapshot(company, viewer)
            transaction_count = (
                request.env["equity.transaction"]
                .sudo()
                .search_count([("partner_id", "=", company.id)])
            )
            if not viewer:
                snapshot["ownership"] = 0.0
            cards.append(
                {
                    "company": company,
                    "currency": snapshot["currency"],
                    "total_valuation": snapshot["total_valuation"],
                    "total_valuation_label": self._equity_format_amount(
                        snapshot["total_valuation"], snapshot["currency"]
                    ),
                    "your_valuation_label": self._equity_format_amount(
                        snapshot["your_valuation"], snapshot["currency"]
                    ),
                    "ownership_label": f"{snapshot['ownership']:.2f}%",
                    "voting_rights_label": f"{snapshot['voting_rights']:.2f}%",
                    "transaction_count": transaction_count,
                }
            )
        return cards

    @http.route("/my/equity", type="http", auth="public", website=True)
    def equity_list(self, access_token=None, **kw):
        user = request.env.user
        token_partner = request.env["res.partner"]
        token = ""
        if access_token:
            token_partner, token = self._equity_parse_access(access_token=access_token)
            if not token:
                raise request.not_found()
        if user._is_public() and not token_partner:
            return request.redirect("/web/login?redirect=/my/equity")
        viewer = token_partner if token_partner else user.partner_id
        Transaction = request.env["equity.transaction"]
        if (
            not token_partner
            and user.has_group("equity.group_equity_viewer")
            and not user._is_public()
        ):
            companies = Transaction.with_user(user).search([]).mapped("partner_id")
        else:
            transactions = Transaction.sudo().search(
                self._equity_own_transaction_domain(viewer)
            )
            companies = transactions.mapped("partner_id")
        companies = companies.sorted(lambda company: (company.name or "", company.id))
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "equity",
                "no_breadcrumbs": True,
                "viewer": viewer,
                "equity_companies": self._equity_company_cards(companies, viewer),
                "equity_access_token": token,
            }
        )
        return request.render("equity.portal_equity_list", values)

    @http.route("/my/equity/<int:partner_id>", type="http", auth="public", website=True)
    def equity_company(self, partner_id, access_token=None, **kw):
        company = request.env["res.partner"].sudo().browse(partner_id).exists()
        if not company:
            raise request.not_found()
        user = request.env.user
        viewer = request.env["res.partner"]
        token = ""
        if access_token:
            token_partner, token = self._equity_resolve_equity_token(
                company, access_token
            )
            if not token:
                raise request.not_found()
            if token_partner == company:
                if not user._is_public() and self._equity_partner_holds(
                    user.partner_id, company
                ):
                    viewer = user.partner_id
            else:
                viewer = token_partner
        else:
            if user._is_public():
                return request.redirect(
                    f"/web/login?redirect=/my/equity/{company.id}"
                )
            if self._equity_internal_can_access_company(company):
                if self._equity_partner_holds(user.partner_id, company):
                    viewer = user.partner_id
                else:
                    viewer = request.env["res.partner"]
            elif user.partner_id == company or self._equity_partner_holds(
                user.partner_id, company
            ):
                viewer = user.partner_id
            else:
                raise request.not_found()
        snapshot = self._equity_snapshot(company, viewer)
        currency = snapshot["currency"]
        today = fields.Date.context_today(request.env.user)
        labels = []
        total_values = []
        your_values = []
        cap_table_model = request.env["equity.cap.table"].sudo()
        for index in range(12):
            point_date = today - relativedelta(months=11 - index)
            cap_table_model.invalidate_model()
            point_snapshot = self._equity_snapshot(
                company, viewer, point_date=point_date
            )
            labels.append(point_date.strftime("%b %Y"))
            total_values.append(point_snapshot["total_valuation"])
            your_values.append(point_snapshot["your_valuation"])
        valuation_chart_props = {
            "companyName": company.name,
            "currency": snapshot["data"].get("currency", {}),
            "kpis": {
                "totalValuation": snapshot["total_valuation"],
                "yourValuation": snapshot["your_valuation"],
                "ownership": snapshot["ownership"],
                "votingRights": snapshot["voting_rights"],
                "totalValuationLabel": self._equity_format_amount(
                    snapshot["total_valuation"], currency
                ),
                "yourValuationLabel": self._equity_format_amount(
                    snapshot["your_valuation"], currency
                ),
                "ownershipLabel": f"{snapshot['ownership']:.2f}%",
                "votingRightsLabel": f"{snapshot['voting_rights']:.2f}%",
            },
            "chart": {
                "labels": labels,
                "totalValues": total_values,
                "yourValues": your_values,
            },
        }
        ledger = self._equity_ledger_rows(company, viewer)
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "equity",
                "no_breadcrumbs": True,
                "company": company,
                "viewer": viewer,
                "snapshot": snapshot,
                "currency": currency,
                "total_valuation_label": self._equity_format_amount(
                    snapshot["total_valuation"], currency
                ),
                "your_valuation_label": self._equity_format_amount(
                    snapshot["your_valuation"], currency
                ),
                "ownership_label": f"{snapshot['ownership']:.2f}%",
                "voting_rights_label": f"{snapshot['voting_rights']:.2f}%",
                "ledger": ledger,
                "valuation_chart_props": valuation_chart_props,
                "equity_access_token": token,
            }
        )
        return request.render("equity.portal_equity_company", values)

    def _equity_ubo_payload(self, company, access_token):
        Ubo = request.env["equity.ubo"].sudo()
        control_methods = [
            {"value": key, "label": label}
            for key, label in Ubo._fields["control_method"].selection
        ]
        auth_rep_roles = [
            {"value": key, "label": label}
            for key, label in Ubo._fields["auth_rep_role"].selection
        ]
        holders = []
        for ubo in company.sudo().ubo_owner_ids:
            holder = ubo.holder_id
            holders.append(
                {
                    "id": ubo.id,
                    "holderId": holder.id,
                    "name": holder.name or "",
                    "email": holder.email or "",
                    "phone": holder.phone or "",
                    "controlMethod": ubo.control_method or "co_1",
                    "ownership": ubo.ownership or 0.0,
                    "votingRights": ubo.voting_rights or 0.0,
                    "startDate": (
                        fields.Date.to_string(ubo.start_date) if ubo.start_date else ""
                    ),
                    "endDate": (
                        fields.Date.to_string(ubo.end_date) if ubo.end_date else ""
                    ),
                    "authRepRole": ubo.auth_rep_role or "",
                    "expirationDate": (
                        fields.Date.to_string(ubo.attachment_expiration_date)
                        if ubo.attachment_expiration_date
                        else ""
                    ),
                    "birthDate": (
                        fields.Date.to_string(holder.birth_date)
                        if holder.birth_date
                        else ""
                    ),
                    "birthPlace": holder.ubo_birth_place or "",
                    "nationalIdentifier": holder.ubo_national_identifier or "",
                    "pep": bool(holder.ubo_pep),
                    "attachments": [
                        {"id": attachment.id, "name": attachment.name}
                        for attachment in ubo.attachment_ids
                    ],
                }
            )
        return {
            "partnerId": company.id,
            "accessToken": access_token,
            "company": company.sudo()._get_ubo_contact_details(),
            "holders": holders,
            "controlMethods": control_methods,
            "authRepRoles": auth_rep_roles,
            "submitUrl": "/my/ubo/submit/data",
        }

    @http.route("/my/ubo", type="http", auth="public", website=True)
    def ubo_form(self, partner_id=None, access_token=None, **kw):
        partner, token = self._equity_parse_access(
            partner_id=partner_id, access_token=access_token
        )
        if not partner:
            raise request.not_found()
        can_fill_form = partner._can_fill_ubo_portal_form()
        if not can_fill_form:
            query = urls.url_encode(
                {"partner_id": partner.id, "access_token": token}
            )
            return request.redirect(f"/my/ubo/submit?{query}")
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "ubo",
                "no_breadcrumbs": True,
                "company": partner,
                "company_details": partner._get_ubo_contact_details(),
                "ubo_form_props": self._equity_ubo_payload(partner, token),
            }
        )
        return request.render("equity.portal_ubo_form", values)

    @http.route("/my/ubo/submit", type="http", auth="public", website=True, methods=["GET", "POST"])
    def ubo_submit(self, partner_id=None, access_token=None, **kw):
        partner, token = self._equity_parse_access(
            partner_id=partner_id, access_token=access_token
        )
        if not partner:
            raise request.not_found()
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "ubo",
                "no_breadcrumbs": True,
                "company": partner,
                "company_details": partner._get_ubo_contact_details(),
                "access_token": token,
            }
        )
        return request.render("equity.portal_ubo_submitted", values)

    @http.route(
        "/my/ubo/submit/data",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
    )
    def ubo_submit_data(self, partner_id=None, access_token=None, data=None, **kw):
        partner, token = self._equity_parse_access(
            partner_id=partner_id, access_token=access_token
        )
        if not partner:
            raise request.not_found()
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                data = {"holders": []}
        if data is None:
            data = {
                key: value
                for key, value in kw.items()
                if key not in ("partner_id", "access_token")
            }
        redirect_query = urls.url_encode(
            {"partner_id": partner.id, "access_token": token}
        )
        redirect_url = f"/my/ubo/submit?{redirect_query}"
        can_fill_form = partner._can_fill_ubo_portal_form()
        if not can_fill_form:
            return {"success": True, "redirect_url": redirect_url, "already_submitted": True}
        result = (
            request.env["equity.ubo"]
            .sudo()
            .with_context(equity_force_ubo_pdf=True)
            .submit_ubo_form_data(partner.id, data or {})
        )
        response = {"success": True, "redirect_url": redirect_url}
        response.update(result)
        return response
