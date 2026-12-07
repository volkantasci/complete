# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    intercompany_generate_bills_refund = fields.Boolean(
        string="Generate Bills and Refunds",
        help=(
            "Automatically create a mirror vendor bill or refund when another group "
            "company posts a customer invoice to this company."
        ),
    )
    intercompany_document_state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("posted", "Validated"),
        ],
        string="Automation",
        default="draft",
        help="Initial status assigned to automatically generated intercompany vendor bills.",
    )
    intercompany_purchase_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Purchase Journal",
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]",
        compute="_compute_intercompany_purchase_journal_id",
        store=True,
        readonly=False,
        help="Purchase journal used to record incoming intercompany vendor bills.",
    )

    @api.depends("intercompany_generate_bills_refund")
    def _compute_intercompany_purchase_journal_id(self):
        journal_model = self.env["account.journal"].sudo()
        for company in self:
            if (
                company.intercompany_purchase_journal_id
                and company.intercompany_purchase_journal_id.company_id == company
            ):
                continue
            company.intercompany_purchase_journal_id = journal_model.search(
                [("type", "=", "purchase"), ("company_id", "=", company.id)],
                order="sequence asc, id asc",
                limit=1,
            )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    intercompany_generate_bills_refund = fields.Boolean(
        related="company_id.intercompany_generate_bills_refund",
        readonly=False,
    )
    intercompany_document_state = fields.Selection(
        related="company_id.intercompany_document_state",
        readonly=False,
    )
    intercompany_purchase_journal_id = fields.Many2one(
        related="company_id.intercompany_purchase_journal_id",
        readonly=False,
    )


class AccountMove(models.Model):
    _inherit = "account.move"

    auto_generated = fields.Boolean(
        string="Auto Generated Document",
        copy=False,
        default=False,
    )
    auto_invoice_id = fields.Many2one(
        comodel_name="account.move",
        string="Source Intercompany Document",
        copy=False,
        readonly=True,
        index="btree_not_null",
        ondelete="set null",
    )

    def _prepare_intercompany_bill_vals(self, target_company):
        self.ensure_one()
        journal = target_company.intercompany_purchase_journal_id or self.env[
            "account.journal"
        ].sudo().search(
            [("type", "=", "purchase"), ("company_id", "=", target_company.id)],
            limit=1,
        )
        mirror_type = "in_invoice" if self.move_type == "out_invoice" else "in_refund"
        line_commands = []
        for line in self.invoice_line_ids:
            if line.display_type in ("line_section", "line_note"):
                line_commands.append((0, 0, {"display_type": line.display_type, "name": line.name}))
                continue
            l_vals = {
                "name": line.name
                or (line.product_id.display_name if line.product_id else _("Intercompany line")),
                "quantity": line.quantity,
                "price_unit": line.price_unit,
                "discount": line.discount,
                "product_uom_id": line.product_uom_id.id if line.product_uom_id else False,
            }
            if line.product_id and (
                not line.product_id.company_id or line.product_id.company_id == target_company
            ):
                l_vals["product_id"] = line.product_id.id
            line_commands.append((0, 0, l_vals))

        return {
            "move_type": mirror_type,
            "company_id": target_company.id,
            "partner_id": self.company_id.partner_id.id,
            "journal_id": journal.id if journal else False,
            "currency_id": self.currency_id.id,
            "invoice_date": self.invoice_date or self.date or fields.Date.context_today(self),
            "invoice_date_due": self.invoice_date_due or False,
            "ref": self.name or self.ref,
            "invoice_origin": _(
                "%(comp)s: %(doc)s", comp=self.company_id.name, doc=self.name or ""
            ),
            "auto_generated": True,
            "auto_invoice_id": self.id,
            "invoice_line_ids": line_commands,
        }

    def _generate_intercompany_bills(self):
        company_model = self.env["res.company"].sudo()
        move_model = self.env["account.move"].sudo()
        for move in self:
            if move.auto_generated or move.move_type not in ("out_invoice", "out_refund"):
                continue
            dest_partner = move.partner_id.commercial_partner_id
            if not dest_partner:
                continue
            target_company = company_model.search(
                [
                    ("partner_id", "=", dest_partner.id),
                    ("id", "!=", move.company_id.id),
                    ("intercompany_generate_bills_refund", "=", True),
                ],
                limit=1,
            )
            if not target_company:
                continue
            already = move_model.search(
                [("auto_invoice_id", "=", move.id), ("company_id", "=", target_company.id)],
                limit=1,
            )
            if already:
                continue
            bill_vals = move._prepare_intercompany_bill_vals(target_company)
            bill = move_model.with_company(target_company).create(bill_vals)
            if target_company.intercompany_document_state == "posted":
                bill.action_post()

    def action_post(self):
        res = super().action_post()
        self.filtered(lambda m: m.state == "posted")._generate_intercompany_bills()
        return res
