# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class FollowupReminderWizard(models.TransientModel):
    _name = "complete.followup.reminder.wizard"
    _description = "Send Payment Reminder"

    partner_ids = fields.Many2many(
        "res.partner",
        string="Partners",
        default=lambda self: self._default_partner_ids(),
    )
    invoice_ids = fields.Many2many(
        "account.move",
        string="Invoices",
        domain=[("move_type", "=", "out_invoice"), ("state", "=", "posted")],
        default=lambda self: self._default_invoice_ids(),
    )
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    channel = fields.Selection(
        selection=[
            ("email", "Email"),
            ("letter", "Letter"),
            ("pdf", "PDF download"),
        ],
        string="Send by",
        default="email",
        required=True,
    )
    include_mutabakat = fields.Boolean(
        string="Attach Balance Confirmation Form",
        help="Attach the Turkish Cari Hesap Mutabakat Formu to the email.",
        default=False,
    )
    subject = fields.Char(
        string="Subject",
        default=lambda self: self.env._("Payment Reminder"),
    )
    body = fields.Html(
        string="Message",
        default="<p>Dear customer, please find the open invoices of your account below. "
                "Kindly settle the overdue amounts at your earliest convenience.</p>",
    )
    preview = fields.Html(string="Preview", compute="_compute_preview")
    invoice_count = fields.Integer(
        string="Overdue Invoices", compute="_compute_preview"
    )
    overdue_amount = fields.Monetary(
        string="Overdue Amount",
        compute="_compute_preview",
        currency_field="currency_id",
    )
    currency_id = fields.Many2one("res.currency", compute="_compute_preview")

    @api.model
    def _default_partner_ids(self):
        if self.env.context.get("active_model") == "res.partner":
            return self.env.context.get("active_ids", [])
        return []

    @api.model
    def _default_invoice_ids(self):
        if self.env.context.get("active_model") == "account.move":
            return self.env.context.get("active_ids", [])
        return []

    def _get_target_partners(self):
        self.ensure_one()
        partners = self.partner_ids
        for invoice in self.invoice_ids:
            if invoice.partner_id and invoice.partner_id not in partners:
                partners |= invoice.partner_id
        return partners

    def _get_overdue_lines(self):
        """Open receivable journal items due before today for the target partners."""
        self.ensure_one()
        partners = self._get_target_partners()
        if not partners:
            return self.env["account.move.line"]
        domain = [
            ("partner_id", "in", partners.ids),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("company_id", "=", self.company_id.id),
            ("date_maturity", "<", fields.Date.context_today(self)),
        ]
        if self.invoice_ids:
            domain.append(("move_id", "in", self.invoice_ids.ids))
        return self.env["account.move.line"].search(domain)

    def _line_in_followup(self, line):
        return not line.partner_id.credit_policy_id.do_nothing

    @api.depends("partner_ids", "invoice_ids", "company_id", "channel")
    def _compute_preview(self):
        for wiz in self:
            wiz.currency_id = wiz.company_id.currency_id
            lines = wiz._get_overdue_lines().filtered(wiz._line_in_followup)
            wiz.overdue_amount = sum(lines.mapped("amount_residual"))
            wiz.invoice_count = len(lines.mapped("move_id"))
            rows = []
            for line in lines:
                move = line.move_id
                rows.append(
                    "<tr><td>{}</td><td>{}</td><td>{}</td>"
                    "<td class='text-end'>{}</td></tr>".format(
                        move.name or "",
                        move.invoice_date or "",
                        line.date_maturity or "",
                        line.amount_residual,
                    )
                )
            if rows:
                wiz.preview = (
                    "<table class='table table-sm'><thead><tr>"
                    "<th>{}</th><th>{}</th><th>{}</th><th class='text-end'>{}</th>"
                    "</tr></thead><tbody>{}</tbody></table>".format(
                        self.env._("Invoice"),
                        self.env._("Invoice Date"),
                        self.env._("Due Date"),
                        self.env._("Overdue Amount"),
                        "".join(rows),
                    )
                )
            else:
                wiz.preview = "<p>{}</p>".format(
                    self.env._("No overdue invoices for the selected partners.")
                )

    def action_send(self):
        self.ensure_one()
        lines = self._get_overdue_lines().filtered(self._line_in_followup)
        if not lines:
            raise UserError(
                self.env._("No overdue invoice was found for the selected partners.")
            )
        moves = lines.mapped("move_id")
        if self.channel == "email" and not any(move.partner_id.email for move in moves):
            raise UserError(self.env._("The selected partners have no email address."))
        attachment = False
        if self.include_mutabakat:
            if self.company_id.country_id.code != "TR":
                raise UserError(
                    self.env._(
                        "The balance confirmation form is only available for companies "
                        "in Türkiye."
                    )
                )
            pdf = self.env["ir.actions.report"]._render_qweb_pdf(
                "complete_account_followup.mutabakat_report",
                self._get_target_partners().ids,
            )
            attachment = self.env["ir.attachment"].create(
                {
                    "name": "Cari Hesap Mutabakat Formu.pdf",
                    "raw": pdf[0],
                    "mimetype": "application/pdf",
                }
            )
        sent = self.env["mail.mail"]
        attachments_by_move = {}
        for move in moves:
            if self.channel == "email":
                partner = move.partner_id
                if not partner.email:
                    continue
                vals = {
                    "subject": self.subject,
                    "body_html": self.body,
                    "email_to": partner.email,
                    "auto_delete": False,
                    "attachment_ids": [Command.set(attachment.ids)] if attachment else [],
                }
                sent |= self.env["mail.mail"].create(vals)
            elif self.channel == "letter":
                pdf = self.env["ir.actions.report"]._render_qweb_pdf(
                    "complete_account_followup.invoice_reminder_report",
                    move.ids,
                    data={"body": self.body},
                )
                attachments_by_move[move.id] = self.env["ir.attachment"].create(
                    {
                        "name": "Reminder-%s.pdf" % (move.name or "invoice"),
                        "raw": pdf[0],
                        "mimetype": "application/pdf",
                    }
                )
        if sent:
            sent.send()
        elif attachments_by_move:
            return {
                "type": "ir.actions.act_url",
                "url": "/web/content/{}?download=true".format(
                    ",".join(str(a.id) for a in attachments_by_move.values())
                ),
                "target": "self",
            }
        self._register_credit_lines(lines, moves)
        return {"type": "ir.actions.act_window_close"}

    def _register_credit_lines(self, lines, moves):
        """Record the sent reminder as an existing OCA credit control line, once per
        move line and controlling date, so a second click does not duplicate."""
        self.ensure_one()
        CreditLine = self.env["credit.control.line"]
        policy = self.company_id.credit_policy_id
        for partner in self._get_target_partners():
            if not policy and partner.credit_policy_id:
                policy = partner.credit_policy_id
        level = (
            policy.level_ids.filtered(lambda lv: lv.channel == "email")[:1]
            or policy.level_ids[:1]
        )
        if not level:
            return
        today = fields.Date.context_today(self)
        channel = "email" if self.channel == "email" else "letter"
        vals = []
        for line in lines:
            existing = CreditLine.search(
                [
                    ("move_line_id", "=", line.id),
                    ("state", "in", ("draft", "queued", "to_be_sent", "sent")),
                    ("policy_id", "=", level.policy_id.id),
                ],
                limit=1,
            )
            if existing:
                if existing.state != "sent":
                    existing.write(
                        {"state": "sent", "date_sent": today, "channel": channel}
                    )
                continue
            vals.append(
                {
                    "date": today,
                    "date_due": line.date_maturity or today,
                    "state": "sent",
                    "channel": channel,
                    "invoice_id": line.move_id.id,
                    "partner_id": line.partner_id.id,
                    "amount_due": line.amount_currency or line.debit or line.credit,
                    "balance_due": line.amount_residual,
                    "move_line_id": line.id,
                    "policy_level_id": level.id,
                    "date_sent": today,
                }
            )
        if vals:
            CreditLine.create(vals)
