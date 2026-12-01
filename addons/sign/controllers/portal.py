# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.http import request


class SignCustomerPortal(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        item_model = request.env["sign.request.item"].sudo()
        if "sign_count" in counters:
            values["sign_count"] = item_model.search_count(
                [("partner_id", "=", partner.id), ("sign_request_id.state", "!=", "shared")]
            )
        if "sign_pending_count" in counters:
            values["sign_pending_count"] = item_model.search_count(
                [
                    ("partner_id", "=", partner.id),
                    ("state", "=", "sent"),
                    ("sign_request_id.state", "=", "sent"),
                ]
            )
        return values

    @http.route(
        ["/my/signatures", "/my/signatures/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_signatures(
        self, page=1, sortby="date", filterby="all", groupby="none", search="", **kw
    ):
        partner = request.env.user.partner_id
        item_model = request.env["sign.request.item"].sudo()
        domain = [("partner_id", "=", partner.id), ("sign_request_id.state", "!=", "shared")]

        searchbar_filters = {
            "all": {"label": _("All"), "domain": []},
            "to_sign": {
                "label": _("To sign"),
                "domain": [("state", "=", "sent"), ("sign_request_id.state", "=", "sent")],
            },
            "signed": {"label": _("Signed"), "domain": [("state", "=", "completed")]},
            "canceled": {
                "label": _("Cancelled"),
                "domain": [
                    "|",
                    ("state", "=", "canceled"),
                    ("sign_request_id.state", "in", ("canceled", "expired")),
                ],
            },
        }
        searchbar_sortings = {
            "date": {"label": _("Newest"), "order": "create_date desc, id desc"},
            "status": {"label": _("Status"), "order": "state asc, id desc"},
            "signing_date": {"label": _("Signing Date"), "order": "signing_date desc, id desc"},
        }
        if filterby not in searchbar_filters:
            filterby = "all"
        if sortby not in searchbar_sortings:
            sortby = "date"
        domain += searchbar_filters[filterby]["domain"]
        if search:
            domain += [("sign_request_id.reference", "ilike", search)]

        total = item_model.search_count(domain)
        pager_vals = portal_pager(
            url="/my/signatures",
            url_args={"sortby": sortby, "filterby": filterby, "groupby": groupby, "search": search},
            total=total,
            page=page,
            step=20,
        )
        items = item_model.search(
            domain,
            order=searchbar_sortings[sortby]["order"],
            limit=20,
            offset=pager_vals["offset"],
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "signatures",
                "sign_items": items,
                "pager": pager_vals,
                "default_url": "/my/signatures",
                "searchbar_sortings": searchbar_sortings,
                "sortby": sortby,
                "searchbar_filters": searchbar_filters,
                "filterby": filterby,
                "search": search,
            }
        )
        return request.render("sign.portal_my_signatures", values)

    @http.route("/my/signature/<int:item_id>", type="http", auth="user", website=True)
    def portal_my_signature_detail(self, item_id, **kw):
        partner = request.env.user.partner_id
        item = request.env["sign.request.item"].sudo().browse(int(item_id)).exists()
        if not item or item.partner_id != partner:
            return request.redirect("/my/signatures")
        req = item.sign_request_id
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "signature_detail",
                "sign_item": item,
                "sign_request": req,
                "sign_url": f"/sign/document/{req.id}/{item.access_token}?portal=1",
                "download_url": f"/sign/download/{req.id}/{item.access_token}/"
                + ("completed" if req.state == "signed" else "origin"),
                "certificate_url": f"/sign/download/{req.id}/{item.access_token}/log",
            }
        )
        return request.render("sign.portal_my_signature_detail", values)
