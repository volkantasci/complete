# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.website_hr_recruitment.controllers.main import WebsiteHrRecruitment
from odoo.http import request


class HrWebsiteRecruitment(
    WebsiteHrRecruitment,
):
    def _capture_referral_reference(self, kwargs=None):
        reference = False
        try:
            reference = request.params.get("utm_reference")
        except Exception:
            reference = False
        if not reference and kwargs:
            reference = kwargs.get("utm_reference")
        if reference:
            request.session["hr_rec_utm_reference"] = reference
        return reference

    @http.route()
    def jobs(self, *args, **kwargs):
        self._capture_referral_reference(kwargs)
        return super().jobs(*args, **kwargs)

    @http.route()
    def job(self, job, **kwargs):
        self._capture_referral_reference(kwargs)
        response = super().job(job, **kwargs)
        return response

    def extract_data(self, model_sudo, values):
        data = super().extract_data(model_sudo, values)
        if model_sudo.model != "hr.applicant":
            return data
        reference = request.session.get("hr_rec_utm_reference")
        if not reference:
            return data
        user_id = False
        if isinstance(reference, str) and reference.startswith("res.users,"):
            raw_id = reference.split(",", 1)[1]
            if raw_id.isdigit():
                user_id = int(raw_id)
        if not user_id:
            return data
        user = request.env["res.users"].sudo().browse(user_id).exists()
        if not user or user.share:
            return data
        source = request.env["utm.mixin"]._utm_ref("utm.utm_source_referral")
        record = data.setdefault("record", {})
        record["ref_user_id"] = user.id
        record["source_id"] = source.id
        return data
