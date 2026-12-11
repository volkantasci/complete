# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import Command, api, fields, models


def _parse_applicant_reference(env, ref_value):
    if not ref_value or not isinstance(ref_value, str) or "," not in ref_value:
        return env["hr.applicant"]
    model_name, raw_id = ref_value.split(",", 1)
    if model_name.strip() != "hr.applicant":
        return env["hr.applicant"]
    try:
        rec_id = int(raw_id.strip())
    except ValueError:
        return env["hr.applicant"]
    return env["hr.applicant"].browse(rec_id).exists()


def _applicant_related_sign_requests(applicant):
    env = applicant.env
    item_model = env["sign.request.item"].sudo()
    req_model = env["sign.request"].sudo()
    reqs = req_model.search([("reference_doc", "=", f"hr.applicant,{applicant.id}")])
    if applicant.sudo().partner_id:
        partner_reqs = item_model.search(
            [("partner_id", "child_of", applicant.sudo().partner_id.id)]
        ).mapped("sign_request_id")
        reqs |= partner_reqs
    return reqs


class CompleteApplicantSign(models.Model):
    _inherit = "hr.applicant"

    sign_request_count = fields.Integer(
        "Signature Requests", related="partner_id.signature_count", groups="sign.group_sign_user"
    )

    def _open_applicant_sign_requests(self) -> dict:
        self.ensure_one()
        requests = _applicant_related_sign_requests(self)
        if len(requests) == 1:
            return requests.go_to_document()
        kanban_view = self.env.ref("sign.view_sign_request_kanban", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "name": self.partner_name or self.display_name,
            "res_model": "sign.request",
            "view_mode": "kanban,list,form",
            "views": [
                (kanban_view.id if kanban_view else False, "kanban"),
                (False, "list"),
                (False, "form"),
            ],
            "domain": [("id", "in", requests.ids)],
            "context": {"create": False},
        }

    def open_applicant_sign_requests(self) -> dict:
        return self._open_applicant_sign_requests()

    def _get_employee_create_vals(self):
        vals = dict(super()._get_employee_create_vals())
        requests = _applicant_related_sign_requests(self)
        if requests:
            existing = list(vals.get("sign_request_ids") or [])
            vals["sign_request_ids"] = existing + [Command.link(req.id) for req in requests]
        return vals


_SIGN_SEND_MODEL = "sign.send.request"


class CompleteSendRequestApplicantDefault(models.TransientModel):
    _inherit = _SIGN_SEND_MODEL

    @api.model
    def _get_default_signer(self, role=None, reference_doc=None):
        ref_str = (
            reference_doc or self.reference_doc or self.env.context.get("default_reference_doc")
        )
        applicant = _parse_applicant_reference(self.env, ref_str)
        if applicant and applicant.sudo().partner_id:
            return applicant.sudo().partner_id
        return super()._get_default_signer(role=role, reference_doc=reference_doc)
