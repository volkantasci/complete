# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request


class WebsiteSignController(http.Controller):
    def _website_sign_enabled(self):
        return bool(
            request.env["ir.config_parameter"].sudo().get_bool("website_sign.enabled", True)
        )

    def _website_sign_templates(self):
        return (
            request.env["website.sign.template"]
            .sudo()
            .search([("active", "=", True)], order="sequence, id")
        )

    @http.route("/sign/request", type="http", auth="public", website=True, methods=["GET", "POST"])
    def website_sign_request(self, **post):
        templates = self._website_sign_templates()
        values = {
            "templates": templates,
            "enabled": self._website_sign_enabled(),
            "values": {
                "name": (post.get("name") or "").strip(),
                "email": (post.get("email") or "").strip(),
                "template_id": post.get("template_id") or "",
                "accepted_terms": post.get("accepted_terms"),
            },
            "errors": [],
        }
        if request.httprequest.method == "POST":
            errors = values["errors"]
            if not values["enabled"]:
                errors.append("Signature requests are currently disabled.")
            name = values["values"]["name"]
            email = values["values"]["email"]
            if not name:
                errors.append("Please enter your full name.")
            if not email or "@" not in email:
                errors.append("Please enter a valid email address.")
            if not values["values"]["accepted_terms"]:
                errors.append("Please accept the e-signature terms.")
            try:
                tpl_id = int(values["values"]["template_id"] or 0)
            except (TypeError, ValueError):
                tpl_id = 0
            tpl = templates.filtered(lambda t: t.id == tpl_id)[:1]
            if not tpl:
                errors.append("Please select the document you want to sign.")
            if not errors:
                partner = request.env["res.partner"].sudo().create({"name": name, "email": email})
                sign_request, signer = tpl._website_sign_prepare_request(
                    name=name, email=email, partner=partner
                )
                values["sign_document_url"] = (
                    f"/sign/document/{sign_request.id}/{signer.access_token}"
                )
                request.session["website_sign_request_id"] = sign_request.id
                values["sign_request"] = sign_request
                return request.render("website_sign.website_sign_request_done", values)
        return request.render("website_sign.website_sign_request_page", values)
