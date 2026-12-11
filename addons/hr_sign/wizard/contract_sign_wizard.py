# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import timedelta
from functools import reduce

from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

_EMP_ROLE_XMLID = "hr_sign.sign_item_role_employee_signatory"


def _common_template_roles(env, templates):
    if not templates:
        return env["sign.item.role"]
    role_sets = [set(tpl.sign_item_role_ids.ids) for tpl in templates]
    shared_ids = sorted(reduce(set.intersection, role_sets)) if role_sets else []
    return env["sign.item.role"].browse(shared_ids)


def _resolve_employee_email(employee, channel: str) -> str:
    emp_su = employee.sudo()
    return (
        (emp_su.work_email or "").strip()
        if channel == "work"
        else (emp_su.private_email or "").strip()
    )


def _resolve_employee_partner(env, employee, channel: str, email: str):
    emp_su = employee.sudo()
    Partner = env["res.partner"].sudo()
    if channel == "work":
        candidate = emp_su.work_contact_id or emp_su.user_id.partner_id
        if candidate:
            if email and not candidate.email:
                candidate.write({"email": email})
            return candidate
    else:
        for existing in (emp_su.work_contact_id, emp_su.user_id.partner_id):
            if existing and (existing.email or "").strip().lower() == email.lower():
                return existing
        matched = Partner.search([("email", "=ilike", email)], order="id asc", limit=1)
        if matched:
            return matched
    return Partner.create({"name": emp_su.name, "email": email})


class HrContractSignDocumentWizard(models.TransientModel):
    _name = "hr.contract.sign.document.wizard"
    _description = "Employee Signature Request Wizard"

    def _default_responsible_id(self):
        return self.env.user if self.env.user.has_group("hr.group_hr_manager") else False

    version_id = fields.Many2one(comodel_name="hr.version", string="Contract Version")
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Employees",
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
        compute="_compute_role_metadata",
        string="Available Roles",
    )
    employee_role_id = fields.Many2one(
        comodel_name="sign.item.role",
        string="Employee Role",
        compute="_compute_employee_role_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', sign_template_responsible_ids)]",
    )
    has_both_template = fields.Boolean(
        compute="_compute_role_metadata",
        string="Two-Signer Template Selected",
    )
    template_warning = fields.Char(
        compute="_compute_possible_template_ids",
        string="Template Notice",
    )
    signing_employee = fields.Selection(
        selection=[("employee", "Employee"), ("hr_responsible", "HR Responsible")],
        string="Signer",
        default="employee",
        required=True,
    )
    subject = fields.Char(string="Subject")
    message = fields.Html(string="Message")
    cc_partner_ids = fields.Many2many(comodel_name="res.partner", string="Copy to")
    attachment_ids = fields.Many2many(comodel_name="ir.attachment", string="Attachment")
    mail_to = fields.Selection(
        selection=[("work", "Work"), ("private", "Private")],
        string="Email",
        default="work",
        required=True,
    )
    mail_displayed = fields.Char(
        string="Resolved Email",
        compute="_compute_mail_displayed",
    )
    is_single_signer = fields.Boolean(
        string="Single Signer Mode",
        compute="_compute_role_metadata",
    )
    show_sign_now = fields.Boolean(
        string="Show Sign Now",
        compute="_compute_role_metadata",
    )

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        ctx = self.env.context
        if not defaults.get("employee_ids") and ctx.get("active_model") == "hr.employee":
            active_ids = ctx.get("active_ids") or (
                [ctx["active_id"]] if ctx.get("active_id") else []
            )
            if active_ids:
                defaults["employee_ids"] = [Command.set(active_ids)]
        if (
            not defaults.get("version_id")
            and ctx.get("active_model") == "hr.version"
            and ctx.get("active_id")
        ):
            ver = self.env["hr.version"].browse(int(ctx["active_id"])).exists()
            if ver:
                defaults["version_id"] = ver.id
                if ver.employee_id and not defaults.get("employee_ids"):
                    defaults["employee_ids"] = [Command.set([ver.employee_id.id])]
        return defaults

    @api.depends("sign_template_ids")
    def _compute_possible_template_ids(self):
        active_templates = self.env["sign.template"].search([("active", "=", True)])
        eligible = active_templates.filtered(lambda tpl: tpl.responsible_count in (1, 2))
        for wiz in self:
            if not eligible:
                wiz.possible_template_ids = eligible
                wiz.template_warning = self.env._(
                    "No active signature templates with one or two signer roles were found."
                )
            elif wiz.sign_template_ids:
                target_count = wiz.sign_template_ids[:1].responsible_count
                wiz.possible_template_ids = eligible.filtered(
                    lambda tpl, cnt=target_count: tpl.responsible_count == cnt
                )
                wiz.template_warning = False
            else:
                wiz.possible_template_ids = eligible
                wiz.template_warning = False

    @api.depends("sign_template_ids", "signing_employee", "employee_ids")
    def _compute_role_metadata(self):
        for wiz in self:
            chosen = wiz.sign_template_ids
            wiz.sign_template_responsible_ids = _common_template_roles(self.env, chosen)
            two_roles = any(tpl.responsible_count == 2 for tpl in chosen)
            wiz.has_both_template = two_roles
            single_mode = bool(chosen) and not two_roles
            wiz.is_single_signer = single_mode
            wiz.show_sign_now = (
                single_mode
                and wiz.signing_employee == "hr_responsible"
                and len(wiz.employee_ids) == 1
                and len(chosen) == 1
            )

    @api.depends("sign_template_responsible_ids")
    def _compute_employee_role_id(self):
        preferred = self.env.ref(_EMP_ROLE_XMLID, raise_if_not_found=False)
        for wiz in self:
            roles = wiz.sign_template_responsible_ids
            role_ids = set(roles._origin.ids or roles.ids)
            if not role_ids:
                wiz.employee_role_id = False
            elif (
                wiz.employee_role_id
                and (wiz.employee_role_id._origin.id or wiz.employee_role_id.id) in role_ids
            ):
                continue
            elif preferred and preferred.id in role_ids:
                wiz.employee_role_id = preferred
            elif len(role_ids) == 1:
                wiz.employee_role_id = self.env["sign.item.role"].browse(next(iter(role_ids)))
            else:
                wiz.employee_role_id = False

    @api.depends("employee_ids", "mail_to")
    def _compute_mail_displayed(self):
        for wiz in self:
            if len(wiz.employee_ids) == 1:
                wiz.mail_displayed = _resolve_employee_email(wiz.employee_ids, wiz.mail_to)
            else:
                wiz.mail_displayed = False

    @api.onchange("sign_template_ids")
    def _onchange_sign_template_subject(self):
        if self.sign_template_ids and not self.subject:
            if len(self.sign_template_ids) == 1:
                self.subject = self.env._("Signature Request - %s", self.sign_template_ids.name)
            else:
                self.subject = self.env._("Signature Request")

    @api.onchange("signing_employee", "employee_ids", "has_both_template")
    def _onchange_cc_partner_ids(self):
        work_contacts = self.env["res.partner"]
        for emp in self.employee_ids.sudo():
            contact = emp.work_contact_id or emp.user_id.partner_id
            if contact:
                work_contacts |= contact
        if not work_contacts:
            return
        if not self.has_both_template and self.signing_employee == "hr_responsible":
            self.cc_partner_ids = [Command.link(pid) for pid in work_contacts.ids]
        else:
            self.cc_partner_ids = [Command.unlink(pid) for pid in work_contacts.ids]

    def action_upload_template_redirect(self):
        return self.env["ir.actions.actions"]._for_xml_id("sign.sign_template_action")

    def _build_missing_email_toast(self, employee):
        kind_label = self.env._("work") if self.mail_to == "work" else self.env._("private")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Missing Email Address"),
                "message": self.env._(
                    "%(emp)s does not have a %(kind)s email configured.",
                    emp=employee.sudo().name,
                    kind=kind_label,
                ),
                "type": "danger",
                "sticky": False,
            },
        }

    def _prepare_signer_commands(self, template, employee_partner):
        roles = template.sign_item_role_ids.sorted(key=lambda r: (r.sequence, r.id))
        if len(roles) == 1:
            sole_role = roles[0]
            if self.signing_employee == "hr_responsible":
                owner = self.responsible_id or self.env.user
                if not owner.partner_id:
                    raise ValidationError(
                        self.env._("Select a responsible user with a contact record.")
                    )
                return [
                    Command.create({"role_id": sole_role.id, "partner_id": owner.partner_id.id})
                ]
            return [Command.create({"role_id": sole_role.id, "partner_id": employee_partner.id})]
        if len(roles) == 2:
            if not self.responsible_id or not self.responsible_id.partner_id:
                raise ValidationError(
                    self.env._("Select an HR Responsible signer for two-role templates.")
                )
            emp_role = self.employee_role_id if self.employee_role_id in roles else roles[0]
            counter_role = (roles - emp_role)[:1]
            return [
                Command.create({"role_id": emp_role.id, "partner_id": employee_partner.id}),
                Command.create(
                    {"role_id": counter_role.id, "partner_id": self.responsible_id.partner_id.id}
                ),
            ]
        raise UserError(
            self.env._(
                "Template '%s' must declare either one or two signer roles.",
                template.name,
            )
        )

    def validate_signature(self):
        self.ensure_one()
        if not self.sign_template_ids:
            raise UserError(self.env._("Choose at least one template to send for signature."))
        needs_emp_email = self.has_both_template or self.signing_employee == "employee"
        partner_by_emp = {}
        if needs_emp_email:
            for emp in self.employee_ids:
                addr = _resolve_employee_email(emp, self.mail_to)
                if not addr:
                    return self._build_missing_email_toast(emp)
                partner_by_emp[emp.id] = _resolve_employee_partner(
                    self.env, emp, self.mail_to, addr
                )

        direct_mode = bool(self.env.context.get("hr_sign_direct"))
        SignRequest = self.env["sign.request"].with_context(no_sign_mail=direct_mode)
        fav_uids = list({self.env.uid, *(self.responsible_id.ids if self.responsible_id else [])})
        created = self.env["sign.request"]
        today = fields.Date.context_today(self)

        for emp in self.employee_ids:
            emp_su = emp.sudo()
            target_version = (
                self.version_id
                if self.version_id and self.version_id.sudo().employee_id.id == emp.id
                else (emp_su.current_version_id or emp_su.version_id)
            )
            ref_doc = (
                f"hr.version,{self.version_id.id}"
                if self.version_id and self.version_id.sudo().employee_id.id == emp.id
                else f"hr.employee,{emp.id}"
            )
            emp_partner = partner_by_emp.get(emp.id)
            emp_requests = self.env["sign.request"]
            for tpl in self.sign_template_ids:
                signer_cmds = self._prepare_signer_commands(tpl, emp_partner)
                req_title = f"{tpl.name} - {emp_su.name}"
                req = SignRequest.create(
                    {
                        "template_id": tpl.id,
                        "reference": req_title,
                        "subject": self.subject or self.env._("Signature Request - %s", tpl.name),
                        "message": self.message or "",
                        "reference_doc": ref_doc,
                        "validity": today + timedelta(days=tpl.signature_request_validity or 60),
                        "attachment_ids": [Command.set(self.attachment_ids.ids)],
                        "favorited_ids": [Command.set(fav_uids)],
                        "request_item_ids": signer_cmds,
                    }
                )
                cc_partners = self.cc_partner_ids
                if cc_partners:
                    req.message_subscribe(partner_ids=cc_partners.ids)
                emp_requests |= req

            emp_su.write({"sign_request_ids": [Command.link(r.id) for r in emp_requests]})
            if target_version:
                target_version.sudo().write(
                    {"sign_request_ids": [Command.link(r.id) for r in emp_requests]}
                )
            doc_links = Markup(", ").join(
                Markup("<a href='#' data-oe-model='sign.request' data-oe-id='%s'>%s</a>")
                % (r.id, r.reference)
                for r in emp_requests
            )
            emp_su.message_post(
                body=Markup("<p>%s %s</p>") % (self.env._("Signature requested for:"), doc_links),
                subtype_xmlid="mail.mt_note",
            )
            created |= emp_requests

        if direct_mode:
            return created
        if len(created) == 1:
            return created.go_to_document()
        return {"type": "ir.actions.act_window_close"}

    def sign_now(self):
        self.ensure_one()
        outcome = self.with_context(hr_sign_direct=True).validate_signature()
        if isinstance(outcome, dict):
            return outcome
        if len(outcome) == 1:
            return outcome.go_to_signable_document()
        return {"type": "ir.actions.act_window_close"}
