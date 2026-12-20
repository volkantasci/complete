# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup, escape
from odoo import Command, _, api, fields, models
from odoo.addons.mail.tools.parser import parse_res_ids
from odoo.exceptions import UserError
from odoo.tools import is_html_empty


class EquityMailComposeMessage(models.TransientModel,):
    _name = "equity.mail.compose.message"
    _inherit = ["mail.composer.mixin"]
    _description = "Equity Mail Composer"

    model = fields.Char(string="Model", required=True)
    res_ids = fields.Char(string="Record IDs", required=True)
    equity_button_text = fields.Char(string="Button Text")
    equity_button_url = fields.Char(string="Button URL")
    equity_button = fields.Html(
        string="Button",
        compute="_compute_equity_button",
        readonly=True,
    )
    author_id = fields.Many2one(
        "res.partner",
        string="Author",
        default=lambda self: self._equity_default_author_id(),
        required=True,
    )
    email_from = fields.Char(
        string="From",
        compute="_compute_email_from",
        store=True,
        readonly=False,
    )
    partner_ids = fields.Many2many("res.partner", string="Recipients")
    partner_ids_all_have_email = fields.Boolean(
        string="All Recipients Have Email",
        compute="_compute_partner_ids_all_have_email",
    )

    @api.depends("model")
    def _compute_render_model(self):
        for wizard in self:
            wizard.render_model = wizard.model or False

    @api.depends("author_id")
    def _compute_email_from(self):
        for wizard in self:
            partner = wizard.author_id
            wizard.email_from = (
                partner.email_formatted
                or partner.email
                or self.env.user.email_formatted
                or self.env.user.email
                or False
            )

    @api.depends("equity_button_text", "equity_button_url")
    @api.model
    def _equity_default_author_id(self):
        return self.env["res.users"].browse(self.env.uid).partner_id.id

    def _compute_equity_button(self) -> None:
        for wizard in self:
            if wizard.equity_button_url and wizard.equity_button_text:
                wizard.equity_button = Markup(
                    '<a href="%s" target="_blank" rel="noopener noreferrer" '
                    'style="display:inline-block;padding:10px 18px;border-radius:6px;'
                    'background-color:#714B67;color:#ffffff;text-decoration:none;'
                    'font-weight:600;">%s</a>'
                ) % (escape(wizard.equity_button_url), escape(wizard.equity_button_text))
            else:
                wizard.equity_button = False

    @api.depends("partner_ids")
    def _compute_partner_ids_all_have_email(self):
        for wizard in self:
            wizard.partner_ids_all_have_email = bool(wizard.partner_ids) and all(
                partner.email for partner in wizard.partner_ids
            )

    def _equity_get_target_partners(self, model, records):
        partners = self.env["res.partner"]
        if model == "equity.transaction":
            for transaction in records:
                recipient = (
                    transaction.subscriber_id
                    or transaction.seller_id
                    or transaction.partner_id
                )
                if recipient:
                    partners |= recipient
        else:
            for record in records:
                if record._name == "res.partner":
                    partners |= record
                elif "partner_id" in record and record.partner_id:
                    partners |= record.partner_id
        return partners

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        model = result.get("model")
        res_ids = result.get("res_ids")
        if isinstance(res_ids, (list, tuple)):
            res_ids = str(list(res_ids))
            result["res_ids"] = res_ids
        template_id = result.get("template_id")
        if template_id:
            template = self.env["mail.template"].sudo().browse(int(template_id)).exists()
            if template:
                if "subject" in fields_list and not result.get("subject"):
                    result["subject"] = template.subject or ""
                if "body" in fields_list and not result.get("body"):
                    result["body"] = template.body_html or ""
        if (
            model
            and res_ids
            and "partner_ids" in fields_list
            and not result.get("partner_ids")
        ):
            ids = parse_res_ids(res_ids, self.env)
            records = self.env[model].sudo().browse(ids).exists()
            partners = self._equity_get_target_partners(model, records)
            if partners:
                result["partner_ids"] = [Command.set(partners.ids)]
        return result

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if isinstance(vals.get("res_ids"), (list, tuple)):
                vals["res_ids"] = str(list(vals["res_ids"]))
        return super().create(vals_list)

    def action_send_mail(self):
        self.ensure_one()
        ids = parse_res_ids(self.res_ids, self.env)
        if not self.model or not ids:
            raise UserError(_("There is no document to send."))
        records = self.env[self.model].sudo().browse(ids).exists()
        if not records:
            raise UserError(_("The selected records no longer exist."))
        partners = self.partner_ids
        if not partners:
            partners = self._equity_get_target_partners(self.model, records)
        if not partners:
            raise UserError(_("Add at least one recipient to send this email."))
        missing_email = partners.filtered(lambda partner: not partner.email)
        if missing_email:
            raise UserError(
                _(
                    "The following recipients have no email address: %s",
                    ", ".join(missing_email.mapped("name")),
                )
            )
        render_context = {
            "equity_button_text": self.equity_button_text or "",
            "equity_button_url": self.equity_button_url or "",
            "equity_button": str(self.equity_button or ""),
        }
        render_wizard = self.with_context(**render_context)
        subjects = (
            render_wizard._render_field("subject", records.ids)
            if self.subject
            else {record_id: (self.subject or "") for record_id in ids}
        )
        bodies = (
            render_wizard._render_field("body", records.ids)
            if not is_html_empty(self.body)
            else {record_id: (self.body or "") for record_id in ids}
        )
        for record in records:
            body = bodies.get(record.id)
            if not body and self.equity_button_url:
                body = str(
                    Markup('<p>%s</p>%s')
                    % (escape(self.subject or ""), self.equity_button or "")
                )
            record.message_post(
                author_id=self.author_id.id,
                body=body or "",
                subject=subjects.get(record.id) or self.subject or "",
                email_from=self.email_from or False,
                email_layout_xmlid="equity.mail_notification_light",
                message_type="email",
                partner_ids=partners.ids,
                subtype_xmlid="mail.mt_comment",
            )
        return {"type": "ir.actions.act_window_close"}
