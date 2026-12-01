# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class ResUsers(models.Model):
    _inherit = "res.users"

    sign_signature_data = fields.Binary(
        string="Stored Signature",
        attachment=True,
        groups="base.group_system",
    )
    sign_initials_data = fields.Binary(
        string="Stored Initials",
        attachment=True,
        groups="base.group_system",
    )
    sign_signature_frame = fields.Binary(
        string="Stored Signature Frame",
        attachment=True,
        groups="base.group_system",
    )
    sign_initials_frame = fields.Binary(
        string="Stored Initials Frame",
        attachment=True,
        groups="base.group_system",
    )
    sign_signature = fields.Binary(
        string="Digital Signature",
        compute="_compute_sign_images",
        inverse="_inverse_sign_signature",
    )
    sign_initials = fields.Binary(
        string="Digital Initials",
        compute="_compute_sign_images",
        inverse="_inverse_sign_initials",
    )

    def _compute_sign_images(self):
        for user in self:
            if user.id == self.env.uid or self.env.user.has_group("base.group_system"):
                usudo = user.sudo()
                user.sign_signature = usudo.sign_signature_data
                user.sign_initials = usudo.sign_initials_data
            else:
                user.sign_signature = False
                user.sign_initials = False

    def _inverse_sign_signature(self):
        for user in self:
            if user.id != self.env.uid and not self.env.user.has_group("base.group_system"):
                raise AccessError(_("You may only update your own stored signature."))
            user.sudo().sign_signature_data = user.sign_signature

    def _inverse_sign_initials(self):
        for user in self:
            if user.id != self.env.uid and not self.env.user.has_group("base.group_system"):
                raise AccessError(_("You may only update your own stored initials."))
            user.sudo().sign_initials_data = user.sign_initials


class ResPartner(models.Model):
    _inherit = "res.partner"

    signature_count = fields.Integer(
        string="Signature Requests",
        compute="_compute_signature_count",
    )

    def _compute_signature_count(self):
        item_model = self.env["sign.request.item"].sudo()
        for partner in self:
            partner.signature_count = item_model.search_count(
                [("partner_id", "child_of", partner.id)]
            )

    def open_signatures(self):
        self.ensure_one()
        req_ids = (
            self.env["sign.request.item"]
            .sudo()
            .search([("partner_id", "child_of", self.id)])
            .mapped("sign_request_id")
            .ids
        )
        return {
            "name": _("Signature Requests"),
            "type": "ir.actions.act_window",
            "res_model": "sign.request",
            "view_mode": "list,kanban,form",
            "views": [[False, "list"], [False, "kanban"], [False, "form"]],
            "domain": [("id", "in", req_ids)],
        }

    def write(self, vals):
        old_emails = {p.id: p.email for p in self} if "email" in vals else {}
        res = super().write(vals)
        if "email" in vals and vals.get("email"):
            changed_ids = [pid for pid, prev in old_emails.items() if prev != vals["email"]]
            if changed_ids:
                pending_items = (
                    self.env["sign.request.item"]
                    .sudo()
                    .search(
                        [
                            ("partner_id", "in", changed_ids),
                            ("state", "=", "sent"),
                            ("sign_request_id.state", "=", "sent"),
                        ]
                    )
                )
                for item in pending_items:
                    item.write(
                        {
                            "access_token": str(uuid.uuid4()),
                            "signer_email": vals["email"],
                        }
                    )
                    self.env["sign.log"].sudo().create(
                        {
                            "sign_request_id": item.sign_request_id.id,
                            "sign_request_item_id": item.id,
                            "partner_id": item.partner_id.id,
                            "user_id": self.env.uid,
                            "action": "update_mail",
                            "request_state": item.sign_request_id.state,
                        }
                    )
                    if item.is_mail_sent:
                        item.send_signature_accesses()
        return res


class ResCompany(models.Model):
    _inherit = "res.company"

    sign_terms = fields.Html(string="Default Sign Terms & Conditions", translate=True)
    sign_terms_html = fields.Html(string="Sign Terms Web Page", translate=True)
    sign_terms_type = fields.Selection(
        [("plain", "Terms in Email"), ("html", "Terms as Web Page")],
        string="Terms Format",
        default="plain",
    )
    signing_certificate_id = fields.Many2one(
        "certificate.certificate",
        string="Signing certificate",
        check_company=True,
        ondelete="set null",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    use_sign_terms = fields.Boolean(
        string="Sign Default Terms & Conditions",
        config_parameter="sign.use_sign_terms",
    )
    sign_terms = fields.Html(
        related="company_id.sign_terms",
        string="Terms & Conditions",
        readonly=False,
    )
    sign_terms_html = fields.Html(
        related="company_id.sign_terms_html",
        string="Terms & Conditions Page",
        readonly=False,
    )
    sign_terms_type = fields.Selection(
        related="company_id.sign_terms_type",
        string="Terms Format",
        readonly=False,
    )
    signing_certificate_id = fields.Many2one(
        related="company_id.signing_certificate_id",
        string="Signing certificate",
        readonly=False,
    )
    group_manage_template_access = fields.Boolean(
        string="Manage template access",
        implied_group="sign.manage_template_access",
    )

    def action_update_sign_terms(self):
        self.ensure_one()
        return {
            "name": _("Signature Terms & Conditions"),
            "type": "ir.actions.act_window",
            "res_model": "res.company",
            "res_id": self.company_id.id,
            "view_mode": "form",
            "views": [[self.env.ref("sign.view_company_sign_terms_form").id, "form"]],
            "target": "new",
        }

    def action_open_certificate_wizard(self):
        self.ensure_one()
        return {
            "name": _("Upload Signing Certificate"),
            "type": "ir.actions.act_window",
            "res_model": "certificate.wizard",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
        }


class MailActivityType(models.Model):
    _inherit = "mail.activity.type"

    category = fields.Selection(
        selection_add=[("sign_request", "Signature")],
        ondelete={"sign_request": "set default"},
    )
    default_sign_template_id = fields.Many2one(
        "sign.template",
        string="Default Signature Template",
        ondelete="set null",
    )


class MailActivityPlanTemplate(models.Model):
    _inherit = "mail.activity.plan.template"

    default_sign_template_id = fields.Many2one(
        "sign.template",
        string="Default Signature Template",
        ondelete="set null",
    )


class MailActivity(models.Model):
    _inherit = "mail.activity"

    sign_request_id = fields.Many2one(
        "sign.request",
        string="Signature Request",
        ondelete="set null",
    )
    sign_template_id = fields.Many2one(
        "sign.template",
        string="Signature Template",
        ondelete="set null",
    )

    def _store_activity_fields(self, res):
        super()._store_activity_fields(res)
        res.attr("sign_request_id", lambda act: act.sign_request_id.id or False)
        res.attr("sign_request_state", lambda act: act.sign_request_id.state or False)
        res.attr(
            "sign_need_my_signature",
            lambda act: bool(act.sign_request_id and act.sign_request_id.need_my_signature),
        )

    def action_send_sign_request(self):
        self.ensure_one()
        tpl = self.sign_template_id or self.activity_type_id.default_sign_template_id
        ctx = {
            "default_activity_id": self.id,
            "default_reference_doc": f"{self.res_model},{self.res_id}"
            if self.res_model and self.res_id and self.res_model != "sign.request"
            else False,
        }
        if tpl:
            ctx["default_template_id"] = tpl.id
        return {
            "name": _("New Signature Request"),
            "type": "ir.actions.act_window",
            "res_model": "sign.send.request",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": ctx,
        }


class MailActivitySchedule(models.TransientModel):
    _inherit = "mail.activity.schedule"

    sign_template_id = fields.Many2one(
        "sign.template",
        string="Signature Template",
        compute="_compute_sign_template_id",
        store=True,
        readonly=False,
    )

    @api.depends("activity_type_id")
    def _compute_sign_template_id(self):
        for rec in self:
            if rec.activity_type_id.category == "sign_request":
                rec.sign_template_id = rec.activity_type_id.default_sign_template_id
            else:
                rec.sign_template_id = False


class IrActionsServer(models.Model):
    _inherit = "ir.actions.server"

    state = fields.Selection(
        selection_add=[("sign", "Request Signature")],
        ondelete={"sign": "cascade"},
    )
    sign_template_id = fields.Many2one(
        "sign.template",
        string="Signature Template",
        ondelete="set null",
    )
    sign_role_ids = fields.One2many(
        "sign.item.role",
        "ir_actions_server_id",
        string="Signer Mappings",
    )

    def _run_action_sign_multi(self, eval_context=None):
        self.ensure_one()
        if not self.sign_template_id:
            raise UserError(_("Configure a Signature Template on this Server Action first."))
        active_model = self.env.context.get("active_model") or self.model_id.model
        active_ids = self.env.context.get("active_ids") or (
            [self.env.context["active_id"]] if self.env.context.get("active_id") else []
        )
        records = self.env[active_model].browse(active_ids) if active_model and active_ids else []
        tpl = self.sign_template_id
        for rec in records:
            signer_cmds = []
            roles = tpl.sign_item_role_ids or self.env.ref(
                "sign.sign_item_role_default", raise_if_not_found=False
            )
            for role in roles:
                mapping = self.sign_role_ids.filtered(lambda r, rn=role.name: r.name == rn)[:1]
                partner = False
                if mapping and mapping.signer_type == "linked_field" and mapping.linked_field_id:
                    val = getattr(rec, mapping.linked_field_id.name, False)
                    if isinstance(val, models.BaseModel) and val._name == "res.partner":
                        partner = val[:1]
                elif mapping and mapping.sign_action_partner_id:
                    partner = mapping.sign_action_partner_id
                elif role.assign_to:
                    partner = role.assign_to
                elif rec._name == "res.partner":
                    partner = rec
                elif "partner_id" in rec._fields and rec.partner_id:
                    partner = rec.partner_id
                if partner:
                    signer_cmds.append((0, 0, {"role_id": role.id, "partner_id": partner.id}))
            if signer_cmds:
                self.env["sign.request"].create(
                    {
                        "template_id": tpl.id,
                        "reference": f"{tpl.name} - {rec.display_name}",
                        "reference_doc": f"{rec._name},{rec.id}"
                        if rec._name != "sign.request" and getattr(rec, "_is_mail_thread", False)
                        else False,
                        "request_item_ids": signer_cmds,
                    }
                )
        return False


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @api.model
    def get_frontend_session_info_sign(self):
        return {
            "is_frontend": True,
            "user_id": self.env.uid,
            "partner_id": self.env.user.partner_id.id,
            "company_id": self.env.company.id,
        }

    @api.model
    def get_translation_frontend_modules(self):
        modules = super().get_translation_frontend_modules()
        if "sign" not in modules:
            modules.append("sign")
        return modules
