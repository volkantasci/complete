# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


class CompleteInterCompanyMove(models.Model):
    _inherit = "account.move"

    auto_generated = fields.Boolean(
        string="Auto Generated Document",
        copy=False,
        default=False,
    )
    auto_invoice_id = fields.Many2one(
        comodel_name="account.move",
        string="Source Invoice",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        candidates = posted.filtered(
            lambda move: move.move_type in ("out_invoice", "out_refund")
            and not move.auto_generated
            and move.partner_id
        )
        if candidates:
            for move in candidates:
                target_companies = move._inter_company_find_target_companies()
                for target_company in target_companies:
                    context = dict(move.env.context)
                    for key in (
                        "default_journal_id",
                        "default_invoice_payment_term_id",
                        "default_move_type",
                    ):
                        context.pop(key, None)
                    move.sudo().with_company(target_company).with_context(
                        context
                    )._inter_company_create_invoices()
        return posted

    def _inter_company_find_target_companies(self):
        """Return the companies that must receive a mirrored bill/refund."""
        self.ensure_one()
        companies = (
            self.env(su=True)["res.company"]._find_company_from_partner(self.partner_id.id)
        )
        return companies.filtered(
            lambda company: company != self.company_id
            and company.intercompany_generate_bills_refund
        )

    def _inter_company_get_target_company(self):
        """Resolve the target company of the mirrored document."""
        self.ensure_one()
        allowed_company_ids = self.env.context.get("allowed_company_ids")
        if allowed_company_ids and len(allowed_company_ids) == 1:
            target = self.env["res.company"].browse(allowed_company_ids[0])
            if target != self.company_id and target.intercompany_generate_bills_refund:
                return target
        targets = self._inter_company_find_target_companies()
        return targets[:1]

    def _inter_company_create_invoices(self) -> models.Model:
        """Create the mirrored vendor bill/refund for this customer document."""
        self.ensure_one()
        # Safety net: never mirror an already auto-generated document nor a
        # vendor document, which guarantees zero recursive loop.
        if self.auto_generated or self.move_type not in ("out_invoice", "out_refund"):
            return self.env["account.move"].browse()
        target_company = self._inter_company_get_target_company()
        if not target_company:
            return self.env["account.move"].browse()
        invoice_type = "in_refund" if self.move_type == "out_refund" else "in_invoice"
        vals = self._inter_company_prepare_invoice_data(invoice_type)
        # Build the bill in memory first: this validates the fiscal position
        # country compatibility and recomputes the purchase taxes while the
        # exact source price_unit and discount are kept on every line.
        preview = self.new(vals)
        if preview.fiscal_position_id:
            allowed_countries = {
                country
                for country in (
                    target_company.account_fiscal_country_id,
                    preview.fiscal_position_id.country_id,
                )
                if country
            }
            incompatible = any(
                tax.country_id and tax.country_id not in allowed_countries
                for tax in preview.invoice_line_ids.mapped("tax_ids")
            )
            if incompatible:
                vals["fiscal_position_id"] = False
                preview = self.new(vals)
        for index, command in enumerate(vals["invoice_line_ids"]):
            if index >= len(preview.invoice_line_ids):
                break
            line_vals = command[2]
            real_tax_ids = [
                tax.id
                for tax in preview.invoice_line_ids[index].tax_ids
                if type(tax.id) is int
            ]
            if real_tax_ids:
                line_vals["tax_ids"] = [(6, 0, real_tax_ids)]
        bill = self.create(vals)
        bill.message_post(
            body=_(
                "Inter-company bill automatically generated from customer "
                "invoice %(source)s of %(source_company)s.",
                source=self.name or f"#{self.id}",
                source_company=self.company_id.display_name,
            )
        )
        if target_company.intercompany_document_state == "posted":
            bill.with_company(target_company).action_post()
        return bill

    def _inter_company_prepare_invoice_data(self, invoice_type: str) -> dict:
        """Return the create values of the mirrored vendor document."""
        self.ensure_one()
        target_company = self._inter_company_get_target_company()
        journal = target_company.intercompany_purchase_journal_id or self.env(su=True)[
            "account.journal"
        ].search(
            [("type", "=", "purchase"), ("company_id", "=", target_company.id)],
            limit=1,
        )
        vals = {
            "move_type": invoice_type,
            "company_id": target_company.id,
            "journal_id": journal.id,
            "partner_id": self.company_id.partner_id.id,
            "currency_id": self.currency_id.id,
            "invoice_date": self.invoice_date or self.date,
            "date": self.date or self.invoice_date,
            "ref": self.name,
            "payment_reference": self.payment_reference or False,
            "invoice_origin": _(
                "%(company)s Invoice: %(name)s",
                company=self.company_id.display_name,
                name=self.name or "",
            ),
            "auto_generated": True,
            "auto_invoice_id": self.id,
            "invoice_line_ids": [
                (0, 0, line._inter_company_prepare_invoice_line_data())
                for line in self.invoice_line_ids
            ],
        }
        if self.invoice_payment_term_id and not self.invoice_payment_term_id.company_id:
            vals["invoice_payment_term_id"] = self.invoice_payment_term_id.id
        fpos = (
            self.env["account.fiscal.position"]
            .with_company(target_company)
            ._get_fiscal_position(self.company_id.partner_id)
        )
        if fpos:
            vals["fiscal_position_id"] = fpos.id
        return vals


class CompleteInterCompanyMoveLine(models.Model):
    _inherit = "account.move.line"

    def _inter_company_prepare_invoice_line_data(self) -> dict:
        """Return the create values of the mirrored line, keeping source prices."""
        self.ensure_one()
        target_company = self.move_id._inter_company_get_target_company()
        vals = {
            "name": self.name,
            "sequence": self.sequence,
            "quantity": self.quantity,
            "price_unit": self.price_unit,
            "discount": self.discount,
        }
        if self.display_type:
            vals["display_type"] = self.display_type
        product = self.product_id
        product_restricted = bool(
            product and product.company_id and product.company_id != target_company
        )
        if not product_restricted:
            vals["product_id"] = product.id or False
            vals["product_uom_id"] = self.product_uom_id.id or False
        distribution = self._inter_company_get_analytic_distribution(
            target_company,
            self.move_id.company_id.partner_id.id,
            False if product_restricted else (product.id or False),
        )
        if distribution:
            vals["analytic_distribution"] = distribution
        return vals

    def _inter_company_get_analytic_distribution(
        self,
        target_company,
        partner_id: int | bool = False,
        product_id: int | bool | None = None,
    ) -> dict | bool:
        """Merge the target company default distribution with portable accounts."""
        self.ensure_one()
        distribution = {}
        adm_model_name = "account.analytic.distribution.model"
        if adm_model_name in self.env.registry and hasattr(
            self.env[adm_model_name], "_get_distribution"
        ):
            try:
                defaults = (
                    self.env[adm_model_name]
                    .with_company(target_company)
                    ._get_distribution(
                        {
                            "partner_id": partner_id
                            or self.move_id.company_id.partner_id.id,
                            "product_id": self.product_id.id
                            if product_id is None
                            else product_id,
                            "company_id": target_company.id,
                        }
                    )
                )
            except Exception:
                defaults = False
            if isinstance(defaults, dict):
                for account_key, percentage in defaults.items():
                    if not str(account_key).startswith("__"):
                        distribution[account_key] = percentage
        if self.analytic_distribution:
            accounts = self.env["account.analytic.account"]
            for account_key, percentage in self.analytic_distribution.items():
                try:
                    account = accounts.browse(int(account_key))
                except (TypeError, ValueError):
                    continue
                if account.exists() and not account.company_id:
                    distribution[account_key] = percentage
        return distribution or False
