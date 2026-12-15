# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.exceptions import UserError

TRAVEL_COMPANY_FIELD = "travel_time_invoicing_product_id"


class FieldServiceTravelProduct(models.Model):
    _inherit = "product.template"

    def _is_use_for_travel_invoice(self):
        self.ensure_one()
        companies = self.env["res.company"].sudo().search([(TRAVEL_COMPANY_FIELD, "in", self.ids)])
        return bool(companies)

    def _unlink_except_use_for_travel_invoice(self):  # travel fee guard
        for template in self:
            if template._is_use_for_travel_invoice():
                companies = (
                    self.env["res.company"]
                    .sudo()
                    .search([(TRAVEL_COMPANY_FIELD, "in", template.ids)])
                )
                raise UserError(
                    _(
                        "%(product)s is configured as the travel fee product for %(companies)s "
                        "and cannot be removed while it is selected for travel fee invoicing.",
                        product=template.display_name,
                        companies=", ".join(companies.mapped("name")),
                    )
                )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_use_for_travel_invoice_ondelete(self):
        self._unlink_except_use_for_travel_invoice()

    def unlink(self):
        self._unlink_except_use_for_travel_invoice()
        return super().unlink()

    def write(self, vals):
        if vals.get("type") and vals["type"] != "service":
            self._unlink_except_use_for_travel_invoice()
        if vals.get("active") is False:
            self._unlink_except_use_for_travel_invoice()
        return super().write(vals)
