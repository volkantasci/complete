# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from urllib.parse import quote

from odoo import http as odoo_http
from odoo.exceptions import ValidationError
from odoo.http import request


class OfferPortalController(odoo_http.Controller):
    def _get_offer(self, offer_id, token=None):
        offer = (
            request.env["hr.contract.salary.offer"]
            .sudo()
            .browse(offer_id)
            .exists()
        )
        if not offer:
            raise request.not_found()
        offer._check_access_token(token)
        return offer

    def _render_portal(self, offer):
        payload = offer._get_salary_package_payload()
        return request.render(
            "hr_contract_salary.salary_package_portal",
            {
                "offer": offer,
                "payload": payload,
                "payload_json": json.dumps(payload),
                "token": offer.access_token,
                "refusal_reasons": request.env[
                    "hr.contract.salary.offer.refusal.reason"
                ]
                .sudo()
                .search(
                    [("active", "=", True)], order="sequence, id"
                ),
            },
        )

    @odoo_http.route(
        "/salary_package/simulation/offer/<int:offer_id>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_offer(self, offer_id, token=None, **kwargs):
        offer = self._get_offer(offer_id, token)
        employee = offer.sudo().employee_id
        if (
            employee
            and employee.user_id
            and request.env.user._is_public()
        ):
            original_path = request.httprequest.full_path or request.httprequest.path
            return request.redirect(
                f"/web/login?redirect={quote(original_path, safe='/')}"
            )
        return self._render_portal(offer)

    @odoo_http.route(
        "/salary_package/simulation/version/<int:version_id>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_version(
        self, version_id, token=None, **kwargs
    ):
        version = (
            request.env["hr.version"]
            .sudo()
            .browse(version_id)
            .exists()
        )
        if not version:
            raise request.not_found()
        offer = (
            version.salary_offer_ids[:1]
            or version.originated_offer_id
            or request.env["hr.contract.salary.offer"]
            .sudo()
            .search(
                [("employee_version_id", "=", version.id)], limit=1
            )
        )
        if not offer or not token or token != offer.access_token:
            raise request.not_found()
        return request.redirect(
            f"/salary_package/simulation/offer/{offer.id}?token={offer.access_token}"
        )

    @odoo_http.route(
        "/salary_package/thank_you/<int:offer_id>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_thank_you(
        self, offer_id, token=None, **kwargs
    ):
        offer = (
            request.env["hr.contract.salary.offer"]
            .sudo()
            .browse(offer_id)
            .exists()
        )
        if not offer or not token or token != offer.access_token:
            raise request.not_found()
        return request.render(
            "hr_contract_salary.salary_package_thank_you",
            {
                "offer": offer,
                "offer_name": offer.display_name,
            },
        )

    @odoo_http.route(
        "/salary_package/update_salary",
        type="jsonrpc",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_update_salary(
        self, offer_id=None, token=None, values=None, **kwargs
    ):
        offer = self._get_offer(offer_id, token)
        values = values or {}
        return {
            "metrics": offer._get_simulated_metrics(values),
            "currency_symbol": offer.currency_id.symbol or "",
        }

    @odoo_http.route(
        "/salary_package/onchange_benefit",
        type="jsonrpc",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_onchange_benefit(
        self, offer_id=None, token=None, payload=None, **kwargs
    ):
        offer = self._get_offer(offer_id, token)
        payload = payload or {}
        return offer._onchange_benefit(payload)

    @odoo_http.route(
        "/salary_package/onchange_personal_info",
        type="jsonrpc",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_onchange_personal_info(
        self, offer_id=None, token=None, payload=None, **kwargs
    ):
        offer = self._get_offer(offer_id, token)
        payload = payload or {}
        return offer._onchange_personal_info(payload)

    @odoo_http.route(
        "/salary_package/submit",
        type="jsonrpc",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_submit(
        self, offer_id=None, token=None, payload=None, **kwargs
    ):
        offer = self._get_offer(offer_id, token)
        payload = payload or {}
        try:
            return offer._submit_salary_package(payload)
        except ValidationError as error:
            return {
                "success": False,
                "error": str(error.args[0] if error.args else error),
            }

    @odoo_http.route(
        "/salary_package/post_feedback",
        type="jsonrpc",
        auth="public",
        website=True,
        sitemap=False,
    )
    def salary_package_post_feedback(
        self, offer_id=None, token=None, payload=None, **kwargs
    ):
        offer = self._get_offer(offer_id, token)
        payload = payload or {}
        return offer._post_feedback(payload)
