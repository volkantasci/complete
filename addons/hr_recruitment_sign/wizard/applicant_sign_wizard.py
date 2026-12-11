# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import timedelta
from functools import reduce

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _intersect_roles(env, templates):
    if not templates:
        return env["sign.item.role"]
    sets = [set(tpl.sign_item_role_ids.ids) for tpl in templates]
    common_ids = sorted(reduce(set.intersection, sets)) if sets else []
    return env["sign.item.role"].browse(common_ids)


def _ensure_applicant_contact(env, applicant):
    app_su = applicant.sudo()
    if app_su.partner_id:
        if not app_su.partner_id.email and app_su.email_from:
            app_su.partner_id.write({"email": app_su.email_from.strip()})
        if not app_su.partner_id.email:
            raise ValidationError(
                env._(
                    "Applicant '%s' requires an email address before signing.", app_su.display_name
                )
            )
        return app_su.partner_id
    email = (app_su.email_from or "").strip()
    name = (app_su.partner_name or app_su.display_name or "").strip()
    if not name or not email:
        raise ValidationError(
            env._(
                "Applicant '%s' needs both a name and email address to create "
                "a contact for signature.",
                app_su.display_name,
            )
        )
    Partner = env["res.partner"].sudo()
    contact = Partner.search([("email", "=ilike", email)], order="id asc", limit=1)
    if not contact:
        contact = Partner.create(
            {"name": name, "email": email, "phone": app_su.partner_phone or False}
        )
    app_su.write({"partner_id": contact.id})
    return contact


class HrRecruitmentSignDocumentWizard(models.TransientModel):
    _name = "hr.recruitment.sign.document.wizard"
    _description = "Applicant Signature Request Wizard"

    def _default_responsible_id(self):
        return self.env.user if self.env.user.has_group("hr.group_hr_manager") else self.env.user

    applicant_ids = fields.Many2many(
        comodel_name="hr.applicant",
        string="Applicants",
        required=True,
    )
    responsible_id = fields.Many2one(
        comodel_name="res.users",
        string="Responsible",
        default=_default_responsible_id,
        domain=lambda self: [("group_ids", "in", self.env.ref("hr.group_hr_manager").id)],
    )
    possible_template_ids = fields.Many2many(
        comodel_name="sign.template",
        compute="_compute_possible_template_ids",
        string="Eligible Templates",
    )
    sign_template_ids = fields.Many2many(
        comodel_name="sign.template",
        string="Documents to sign",
        domain="[('id', 'in', possible_template_ids)]",
        required=True,
    )
    sign_template_responsible_ids = fields.Many2many(
        comodel_name="sign.item.role",
        compute="_compute_role_info",
        string="Shared Roles",
    )
    applicant_role_id = fields.Many2one(
        comodel_name="sign.item.role",
        string="Applicant Role",
        compute="_compute_applicant_role_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', sign_template_responsible_ids)]",
    )
    has_both_template = fields.Boolean(
        compute="_compute_role_info",
        string="Has Two-Role Template",
    )
    template_warning = fields.Char(
        compute="_compute_possible_template_ids",
        string="Template Alert",
    )
    subject = fields.Char(string="Subject")
    message = fields.Html(string="Message")
    cc_partner_ids = fields.Many2many(comodel_name="res.partner", string="Copy to")
    attachment_ids = fields.Many2many(comodel_name="ir.attachment", string="Attachment")

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        ctx = self.env.context
        if not defaults.get("applicant_ids") and ctx.get("active_model") == "hr.applicant":
            active_ids = ctx.get("active_ids") or (
                [ctx["active_id"]] if ctx.get("active_id") else []
            )
            if active_ids:
                defaults["applicant_ids"] = [Command.set(active_ids)]
        return defaults

    @api.depends("sign_template_ids")
    def _compute_possible_template_ids(self):
        eligible = (
            self.env["sign.template"]
            .search([("active", "=", True)])
            .filtered(lambda tpl: tpl.responsible_count in (1, 2))
        )
        for wiz in self:
            if not eligible:
                wiz.possible_template_ids = eligible
                wiz.template_warning = self.env._(
                    "No active signature templates with one or two signer roles are available."
                )
            elif wiz.sign_template_ids:
                shared = _intersect_roles(self.env, wiz.sign_template_ids)
                shared_ids = set(shared.ids)
                wiz.possible_template_ids = eligible.filtered(
                    lambda tpl, sids=shared_ids: bool(set(tpl.sign_item_role_ids.ids) & sids)
                )
                wiz.template_warning = False
            else:
                wiz.possible_template_ids = eligible
                wiz.template_warning = False

    @api.depends("sign_template_ids")
    def _compute_role_info(self):
        for wiz in self:
            chosen = wiz.sign_template_ids
            wiz.sign_template_responsible_ids = _intersect_roles(self.env, chosen)
            wiz.has_both_template = any(tpl.responsible_count == 2 for tpl in chosen)

    @api.depends("sign_template_responsible_ids")
    def _compute_applicant_role_id(self):
        emp_role = self.env.ref(
            "hr_sign.sign_item_role_employee_signatory", raise_if_not_found=False
        )
        for wiz in self:
            roles = wiz.sign_template_responsible_ids
            role_ids = set(roles._origin.ids or roles.ids)
            if not role_ids:
                wiz.applicant_role_id = False
            elif (
                wiz.applicant_role_id
                and (wiz.applicant_role_id._origin.id or wiz.applicant_role_id.id) in role_ids
            ):
                continue
            elif emp_role and emp_role.id in role_ids:
                wiz.applicant_role_id = emp_role
            elif len(role_ids) == 1:
                wiz.applicant_role_id = self.env["sign.item.role"].browse(next(iter(role_ids)))
            else:
                wiz.applicant_role_id = False

    @api.onchange("sign_template_ids")
    def _onchange_templates_default_subject(self):
        if self.sign_template_ids and not self.subject:
            if len(self.sign_template_ids) == 1:
                self.subject = self.env._("Signature Request - %s", self.sign_template_ids.name)
            else:
                self.subject = self.env._("Signature Request")

    def _build_applicant_signer_lines(self, template, applicant_partner):
        roles = template.sign_item_role_ids.sorted(key=lambda r: (r.sequence, r.id))
        if len(roles) == 1:
            return [
                Command.create({"role_id": roles[0].id, "partner_id": applicant_partner.id}),
            ], [applicant_partner.display_name]
        if len(roles) == 2:
            if not self.responsible_id or not self.responsible_id.partner_id:
                raise ValidationError(
                    self.env._("Assign a Responsible co-signer before sending a two-role template.")
                )
            app_role = self.applicant_role_id if self.applicant_role_id in roles else roles[0]
            resp_role = (roles - app_role)[:1]
            resp_partner = self.responsible_id.partner_id
            lines = [
                Command.create({"role_id": app_role.id, "partner_id": applicant_partner.id}),
                Command.create({"role_id": resp_role.id, "partner_id": resp_partner.id}),
            ]
            names = [applicant_partner.display_name, resp_partner.display_name]
            return lines, names
        raise UserError(
            self.env._("Template '%s' must define either one or two signer roles.", template.name)
        )

    def validate_signature(self):
        self.ensure_one()
        if not self.sign_template_ids:
            raise UserError(self.env._("Select at least one signature template first."))
        SignRequest = self.env["sign.request"]
        fav_uids = list({self.env.uid, *(self.responsible_id.ids if self.responsible_id else [])})
        today = fields.Date.context_today(self)
        created = SignRequest.browse()

        for applicant in self.applicant_ids:
            contact = _ensure_applicant_contact(self.env, applicant)
            app_requests = SignRequest.browse()
            signatory_names: list[str] = []
            for tpl in self.sign_template_ids:
                signer_cmds, names = self._build_applicant_signer_lines(tpl, contact)
                for nm in names:
                    if nm not in signatory_names:
                        signatory_names.append(nm)
                req = SignRequest.create(
                    {
                        "template_id": tpl.id,
                        "reference": f"{tpl.name} - {applicant.partner_name or contact.name}",
                        "subject": self.subject or self.env._("Signature Request - %s", tpl.name),
                        "message": self.message or "",
                        "reference_doc": f"hr.applicant,{applicant.id}",
                        "validity": today + timedelta(days=tpl.signature_request_validity or 60),
                        "attachment_ids": [Command.set(self.attachment_ids.ids)],
                        "favorited_ids": [Command.set(fav_uids)],
                        "request_item_ids": signer_cmds,
                    }
                )
                if self.cc_partner_ids:
                    req.message_subscribe(partner_ids=self.cc_partner_ids.ids)
                app_requests |= req

            applicant.sudo().message_post_with_source(
                "hr_recruitment_sign.message_signature_request",
                render_values={
                    "requestor": self.env.user,
                    "requests": app_requests,
                    "signatory_names": signatory_names,
                },
                subtype_xmlid="mail.mt_note",
            )
            created |= app_requests

        if len(created) == 1 and self.responsible_id == self.env.user:
            return created.go_to_document()
        return {"type": "ir.actions.act_window_close"}
