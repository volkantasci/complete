# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models

RELATION = "planning_field_service_slot_lot_rel"
EQUIPMENT_GROUP = "planning.group_field_service_allow_equipment"
SKIP_INVERSE = "fsm_stock_skip_inverse"


class FieldServiceStockSlot(models.Model):
    _inherit = "planning.slot"

    lot_ids = fields.Many2many(
        "stock.lot",
        relation=RELATION,
        column1="slot_id",
        column2="lot_id",
        string="Equipment",
        compute="_compute_lot_ids",
        inverse="_inverse_lot_ids",
        store=True,
        readonly=False,
        check_company=True,
        copy=False,
    )
    is_planning_admin = fields.Boolean(
        string="Is Planning Administrator", compute="_compute_is_planning_admin"
    )
    product_document_count = fields.Integer(
        string="Documents", compute="_compute_product_document_count", compute_sudo=True
    )

    @api.depends("company_id", "partner_id")
    def _compute_lot_ids(self):
        Lot = self.env["stock.lot"].sudo()
        for slot in self:
            partner = slot.partner_id
            if not partner:
                slot.lot_ids = Lot
                continue
            commercial = partner.commercial_partner_id
            partners = commercial | commercial.child_ids
            domain = [("partner_ids", "in", partners.ids)]
            if slot.company_id:
                domain.append(("company_id", "in", [slot.company_id.id, False]))
            slot.lot_ids = Lot.search(domain)

    def _inverse_lot_ids(self):
        if self.env.context.get(SKIP_INVERSE):
            return
        for slot in self:
            partner = slot.partner_id
            lots = slot.lot_ids
            valid = lots.browse()
            if partner and lots:
                commercial = partner.commercial_partner_id
                allowed_partners = (commercial | commercial.child_ids).ids
                allowed_set = set(allowed_partners)
                comp = slot.company_id

                def _matches(lot, allowed=allowed_set, company=comp):
                    return any(
                        p.commercial_partner_id.id in allowed for p in lot.partner_ids
                    ) and (not lot.company_id or lot.company_id == company)

                valid = lots.filtered(_matches)
            if valid != lots:
                slot.with_context(**{SKIP_INVERSE: True}).write({"lot_ids": [(6, 0, valid.ids)]})

    @api.depends_context("uid")
    def _compute_is_planning_admin(self):  # admin flag helper
        is_admin = self.env.su or self.env.user.has_group("planning.group_planning_manager")
        for slot in self:
            slot.is_planning_admin = is_admin

    @api.depends("lot_ids")
    def _compute_product_document_count(self):
        for slot in self:
            slot.product_document_count = len(slot._get_product_documents())

    def _get_product_documents(self):
        self.ensure_one()
        products = self.lot_ids.mapped("product_id")
        templates = products.mapped("product_tmpl_id")
        return (products.product_document_ids | templates.product_document_ids).filtered(
            lambda doc: doc.active
        )

    def _get_product_document_domain(self):
        self.ensure_one()
        return [("id", "in", self._get_product_documents().ids)]

    def action_open_documents(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Documents"),
            "res_model": "product.document",
            "view_mode": "kanban,list,form",
            "domain": self._get_product_document_domain(),
            "context": {"create": False, "edit": False},
            "target": "current",
        }

    def _get_report_equipment_rows(self):
        self.ensure_one()
        return [
            {
                "product": lot.product_id.display_name,
                "lot": lot.name,
            }
            for lot in self.lot_ids
        ]
