# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from collections import defaultdict

from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare

_DRAFT_STATE = "draft"


def _merge_origin_tokens(existing_origin: str | bool, new_token: str) -> str:
    tokens = [chunk.strip() for chunk in (existing_origin or "").split(",") if chunk.strip()]
    if new_token and new_token not in tokens:
        tokens.append(new_token)
    return ", ".join(tokens)


def _rfq_line_name(row, vendor_lang: str | bool, creator_lang: str | bool) -> str | bool:
    """Resolve the RFQ line description from the approval line and languages.

    A description left at the requester's default purchase text is treated
    as untouched and replaced with the vendor-language purchase text.
    """
    product = row.product_id
    creator_product = (
        product.with_context(lang=creator_lang) if creator_lang else product
    )
    creator_description = (
        creator_product.description_purchase or creator_product.display_name
    )
    vendor_product = (
        product.with_context(lang=vendor_lang) if vendor_lang else product
    )
    vendor_description = vendor_product.description_purchase
    current = row.description or ""
    if not current or current == creator_description:
        return vendor_description or False
    return current


def _format_po_bullet_summary(heading: str, grouped_entries: dict) -> Markup:
    rows = []
    for order, line_items in grouped_entries.items():
        details = ", ".join(
            f"{prod_name} ({qty:g} {uom_label})".strip() for prod_name, qty, uom_label in line_items
        )
        link = order._get_html_link() if hasattr(order, "_get_html_link") else order.display_name
        rows.append(Markup("<li>%s: %s</li>") % (link, details))
    return Markup("<p>%s</p><ul>%s</ul>") % (heading, Markup("").join(rows))


def _resolve_supplier_pricelist(product, company, qty_in_base_uom: float):
    scoped = product.with_company(company)
    matched = scoped._select_seller(quantity=qty_in_base_uom)
    if isinstance(matched, dict):
        matched = matched.get("supplierinfo") or product.env["product.supplierinfo"]
    if matched:
        return matched
    fallback_candidates = scoped.seller_ids.filtered(
        lambda info: not info.company_id or info.company_id == company
    )
    return fallback_candidates[:1]


class PurchaseApprovalCategory(models.Model):
    _inherit = "approval.category"

    create_rfq = fields.Boolean(
        string="Create RFQ's",
        help="Allow buyers to turn approved product lines in this category into draft RFQs.",
    )

    @api.onchange("create_rfq")
    def _onchange_create_rfq(self) -> None:
        for category in self:
            if category.create_rfq:
                category.has_product = "required"
                category.has_quantity = "required"

    @api.model_create_multi
    def create(self, vals_list):
        normalized = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            if vals.get("create_rfq"):
                vals["has_product"] = "required"
                vals["has_quantity"] = "required"
            normalized.append(vals)
        return super().create(normalized)

    def write(self, vals):
        if vals.get("create_rfq"):
            vals = dict(vals, has_product="required", has_quantity="required")
        return super().write(vals)


class PurchaseApprovalProductLine(models.Model):
    _inherit = "approval.product.line"

    product_id = fields.Many2one(
        domain=lambda row: row._domain_product_id(),
    )
    product_template_id = fields.Many2one(
        comodel_name="product.template",
        related="product_id.product_tmpl_id",
        readonly=True,
    )
    po_uom_qty = fields.Float(
        string="Purchase Quantity",
        compute="_compute_po_uom_qty",
        digits="Product Unit",
    )
    purchase_order_line_id = fields.Many2one(
        comodel_name="purchase.order.line",
        string="Purchase Order Line",
        copy=False,
        ondelete="set null",
    )
    seller_id = fields.Many2one(
        comodel_name="product.supplierinfo",
        string="Vendors",
        compute="_compute_seller_id",
        store=True,
        readonly=False,
        domain=(
            "[('product_tmpl_id', '=', product_template_id), "
            "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
        ),
    )
    has_no_seller = fields.Boolean(
        string="Missing Vendor",
        compute="_compute_has_no_seller",
    )

    def _domain_product_id(self):
        cat_id = self.env.context.get("default_category_id")
        if cat_id:
            category = self.env["approval.category"].sudo().browse(int(cat_id)).exists()
            if category and category.create_rfq:
                return [("purchase_ok", "=", True)]
        if self.env.context.get("approval_create_rfq"):
            return [("purchase_ok", "=", True)]
        return []

    @api.depends("approval_request_id.create_rfq", "product_uom_id", "quantity", "product_id")
    def _compute_po_uom_qty(self) -> None:
        for row in self:
            if row.approval_request_id.create_rfq and row.product_id:
                target_uom = row.product_id.uom_id
                source_uom = row.product_uom_id or target_uom
                row.po_uom_qty = source_uom._compute_quantity(
                    row.quantity, target_uom, rounding_method="HALF-UP"
                )
            else:
                row.po_uom_qty = 0.0

    @api.depends("product_id", "po_uom_qty", "company_id", "approval_request_id.create_rfq")
    def _compute_seller_id(self):
        for row in self:
            if not row.product_id or not row.approval_request_id.create_rfq:
                row.seller_id = False
                continue
            company = row.company_id or row.approval_request_id.company_id or self.env.company
            row.seller_id = _resolve_supplier_pricelist(row.product_id, company, row.po_uom_qty)

    @api.depends("product_id", "seller_id", "approval_request_id.create_rfq")
    def _compute_has_no_seller(self) -> None:
        for row in self:
            row.has_no_seller = bool(
                row.approval_request_id.create_rfq and row.product_id and not row.seller_id
            )

    def _get_seller_info(self):
        self.ensure_one()
        if self.seller_id:
            return self.seller_id
        company = self.company_id or self.approval_request_id.company_id or self.env.company
        if not self.product_id:
            return self.env["product.supplierinfo"]
        return _resolve_supplier_pricelist(self.product_id, company, self.po_uom_qty)

    def _check_products_vendor(self) -> None:
        missing_names = [
            row.product_id.display_name or row.description or self.env._("Unnamed product")
            for row in self
            if not row._get_seller_info()
        ]
        if missing_names:
            raise UserError(
                self.env._(
                    "Assign a vendor on the approval line or product supplier list before "
                    "generating RFQs for: %s.",
                    ", ".join(dict.fromkeys(missing_names)),
                )
            )

    def _get_purchase_orders_domain(self, vendor) -> list[tuple]:
        self.ensure_one()
        seller = self._get_seller_info()
        company = self.company_id or self.approval_request_id.company_id or self.env.company
        currency = seller.currency_id or vendor.property_purchase_currency_id or company.currency_id
        currency_id = currency.id
        return [
            ("company_id", "=", company.id),
            ("partner_id", "=", vendor.id),
            ("currency_id", "=", currency_id),
            ("state", "=", _DRAFT_STATE),
        ]

    def _get_purchase_order_values(self, vendor) -> dict:
        self.ensure_one()
        seller = self._get_seller_info()
        company = self.company_id or self.approval_request_id.company_id or self.env.company
        scoped_vendor = vendor.with_company(company)
        currency = (
            seller.currency_id or scoped_vendor.property_purchase_currency_id or company.currency_id
        )
        fiscal_env = self.env["account.fiscal.position"].with_company(company)
        fpos = fiscal_env._get_fiscal_position(scoped_vendor)
        return {
            "partner_id": vendor.id,
            "company_id": company.id,
            "currency_id": currency.id,
            "payment_term_id": scoped_vendor.property_supplier_payment_term_id.id or False,
            "fiscal_position_id": fpos.id if fpos else False,
            "origin": self.approval_request_id.name or "",
        }


class PurchaseApprovalRequest(models.Model):
    _inherit = "approval.request"

    create_rfq = fields.Boolean(related="category_id.create_rfq", readonly=True)
    purchase_order_count = fields.Integer(
        string="Purchase Orders",
        compute="_compute_purchase_order_count",
        groups="purchase.group_purchase_user",
    )

    @api.depends("product_line_ids.purchase_order_line_id.order_id")
    def _compute_purchase_order_count(self):
        for req in self:
            orders = req.sudo().product_line_ids.mapped("purchase_order_line_id.order_id")
            req.purchase_order_count = len(orders)

    def action_confirm(self):
        for req in self:
            if req.create_rfq and not req.product_line_ids:
                raise UserError(
                    self.env._(
                        "Add at least one product line before submitting a purchase approval."
                    )
                )
        return super().action_confirm()

    def action_approve(self, approver=None) -> object:
        for req in self:
            if req.create_rfq and any(not line.product_id for line in req.product_line_ids):
                raise UserError(
                    self.env._(
                        "Select a catalog product on every line before approving this request."
                    )
                )
        return super().action_approve(approver=approver)

    def action_create_purchase_orders(self) -> bool:
        self.ensure_one()
        self.env["purchase.order"].check_access("create")
        if self.sudo().product_line_ids.filtered("purchase_order_line_id"):
            return True
        if self.request_status != "approved":
            raise UserError(self.env._("Only approved requests can generate draft RFQs."))
        lines = self.product_line_ids
        if not lines:
            raise UserError(self.env._("Add at least one product line before generating RFQs."))
        lines._check_products_vendor()
        created_map = self._create_purchase_orders()
        if created_map:
            self._log_rfq_creation_note(created_map)
        return True

    def _create_purchase_orders(self) -> dict:
        self.ensure_one()
        PoModel = self.env["purchase.order"]
        PolModel = self.env["purchase.order.line"]
        summary_by_order: dict = defaultdict(list)

        for row in self.product_line_ids:
            if row.purchase_order_line_id:
                continue
            seller = row._get_seller_info()
            vendor = seller.partner_id
            vendor_lang = vendor.lang or self.env.lang or "en_US"
            creator_lang = row.create_uid.lang or self.env.lang or "en_US"
            line_name = _rfq_line_name(row, vendor_lang, creator_lang)
            company = row.company_id or self.company_id or self.env.company
            po_env = PoModel.with_company(company)
            pol_env = PolModel.with_company(company)

            domain = row._get_purchase_orders_domain(vendor)
            target_po = po_env.search(domain, order="id asc", limit=1)
            if not target_po:
                target_po = po_env.create(row._get_purchase_order_values(vendor))
            else:
                merged_origin = _merge_origin_tokens(target_po.origin, self.name or "")
                if merged_origin != (target_po.origin or ""):
                    target_po.write({"origin": merged_origin})

            src_uom = row.product_uom_id or row.product_id.uom_id
            target_uom = seller.uom_id or row.product_id.uom_id
            converted_qty = src_uom._compute_quantity(
                row.quantity, target_uom, rounding_method="HALF-UP"
            )
            existing_pol = target_po.order_line.filtered(
                lambda line, p=row.product_id, u=target_uom, n=line_name: (
                    not line.display_type
                    and line.product_id == p
                    and line.uom_id == u
                    and (line.name or "") == (n or "")
                )
            )[:1]

            if existing_pol:
                existing_pol.write({"product_qty": existing_pol.product_qty + converted_qty})
                linked_pol = existing_pol
            else:
                pol_ctx = (
                    {"procurement_values": {"force_uom": True}}
                    if target_uom != row.product_id.uom_id
                    else {}
                )
                pol_vals = pol_env.with_context(**pol_ctx)._prepare_purchase_order_line(
                    row.product_id,
                    converted_qty,
                    target_uom,
                    company,
                    vendor,
                    target_po,
                )
                if seller.price and not pol_vals.get("price_unit"):
                    pol_vals["price_unit"] = seller.price
                pol_vals["name"] = line_name or ""
                linked_pol = pol_env.create(pol_vals)

            row.sudo().write({"purchase_order_line_id": linked_pol.id, "seller_id": seller.id})
            summary_by_order[target_po].append(
                (row.product_id.display_name, converted_qty, target_uom.display_name)
            )
        return summary_by_order

    def _log_rfq_creation_note(self, summary_by_order: dict):
        self.ensure_one()
        body = _format_po_bullet_summary(
            self.env._("Generated or updated draft Requests for Quotation:"),
            summary_by_order,
        )
        self.sudo().message_post(body=body, subtype_xmlid="mail.mt_note")

    def _revert_linked_purchase_orders(self):
        warning_type_xmlid = "mail.mail_activity_data_warning"
        for req in self:
            linked_rows = req.sudo().product_line_ids.filtered("purchase_order_line_id")
            if not linked_rows:
                continue
            removed_drafts: dict = defaultdict(list)
            untouched_orders: dict = defaultdict(list)
            affected_draft_pos = self.env["purchase.order"].sudo()

            for row in linked_rows:
                pol = row.purchase_order_line_id
                order = pol.order_id
                src_uom = row.product_uom_id or row.product_id.uom_id
                po_uom = pol.uom_id or row.product_id.uom_id
                delta_qty = src_uom._compute_quantity(
                    row.quantity, po_uom, rounding_method="HALF-UP"
                )
                row.write({"purchase_order_line_id": False})
                entry = (row.product_id.display_name, delta_qty, po_uom.display_name)
                if order.state == _DRAFT_STATE:
                    removed_drafts[order].append(entry)
                    affected_draft_pos |= order
                    remaining = pol.product_qty - delta_qty
                    digits = self.env["decimal.precision"].precision_get("Product Unit")
                    if float_compare(remaining, 0.0, precision_digits=digits) <= 0:
                        pol.unlink()
                    else:
                        pol.write({"product_qty": remaining})
                else:
                    untouched_orders[order].append(entry)

            order_names = {order.id: order.name for order in affected_draft_pos}
            for draft_po in affected_draft_pos.exists():
                product_lines = draft_po.order_line.filtered(lambda ln: not ln.display_type)
                if not product_lines:
                    draft_po.button_cancel()
                    draft_po.unlink()

            if removed_drafts:
                chunks = []
                for order, items in removed_drafts.items():
                    label = (
                        order.name
                        if order.exists()
                        else order_names.get(order.id, self.env._("Draft RFQ"))
                    )
                    detail = ", ".join(f"{nm} ({q:g} {um})" for nm, q, um in items)
                    chunks.append(Markup("<li>%s: %s</li>") % (label, detail))
                note = Markup("<p>%s</p><ul>%s</ul>") % (
                    self.env._("Removed approval quantities from draft Requests for Quotation:"),
                    Markup("").join(chunks),
                )
                req.sudo().message_post(body=note, subtype_xmlid="mail.mt_note")

            if untouched_orders:
                req.sudo().message_post(
                    body=_format_po_bullet_summary(
                        self.env._(
                            "Linked purchase orders already left Draft state "
                            "and require manual review:"
                        ),
                        untouched_orders,
                    ),
                    subtype_xmlid="mail.mt_note",
                )
                for order, items in untouched_orders.items():
                    warning_note = self.env["ir.qweb"]._render(
                        "approvals_purchase.exception_approval_request_canceled",
                        {"approval_request": req, "affected_items": items},
                    )
                    order.activity_schedule(
                        warning_type_xmlid,
                        note=warning_note,
                        user_id=order.user_id.id or self.env.uid,
                    )

    def action_cancel(self):
        self._revert_linked_purchase_orders()
        return super().action_cancel()

    def action_open_purchase_orders(self) -> dict:
        self.ensure_one()
        orders = self.sudo().product_line_ids.mapped("purchase_order_line_id.order_id")
        if len(orders) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": orders.display_name,
                "res_model": "purchase.order",
                "res_id": orders.id,
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Purchase Orders"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", orders.ids)],
        }


class PurchaseOrderApprovalSync(models.Model):
    _inherit = "purchase.order"

    def write(self, vals):
        prior_states = {}
        if "state" in vals:
            selection_labels = dict(self._fields["state"]._description_selection(self.env))
            for order in self:
                prior_states[order.id] = (
                    order.state,
                    selection_labels.get(order.state, order.state),
                )
        result = super().write(vals)
        if prior_states:
            selection_labels = dict(self._fields["state"]._description_selection(self.env))
            line_model = self.env["approval.product.line"].sudo()
            for order in self:
                old_key, old_label = prior_states.get(order.id, (None, None))
                if not old_key or old_key == order.state:
                    continue
                new_label = selection_labels.get(order.state, order.state)
                linked = line_model.search([("purchase_order_line_id.order_id", "=", order.id)])
                if not linked:
                    continue
                by_request: dict = defaultdict(list)
                for row in linked:
                    uom_name = (row.product_uom_id or row.product_id.uom_id).display_name
                    by_request[row.approval_request_id].append(
                        f"{row.product_id.display_name} ({row.quantity:g} {uom_name})"
                    )
                link = order._get_html_link()
                for req, prod_labels in by_request.items():
                    req.message_post(
                        body=Markup("<p>%s</p>")
                        % self.env._(
                            "Purchase order %(order)s moved from %(old)s to %(new)s "
                            "for: %(items)s.",
                            order=link,
                            old=old_label,
                            new=new_label,
                            items=", ".join(prod_labels),
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
        return result


class ResPartnerApprovalPurchase(models.Model):
    _inherit = "res.partner"

    def _default_category(self) -> object:
        if self.env.context.get("unset_res_partner_category_id"):
            return self.env["res.partner.category"]
        default_cats = super()._default_category()
        return default_cats
