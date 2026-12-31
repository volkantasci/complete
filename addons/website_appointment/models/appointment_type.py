# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AppointmentType(models.Model):
    _name = "appointment.type"
    _inherit = ["appointment.type", "website.multi.mixin"]

    website_menu_ids = fields.Many2many("website.menu", string="Website Menus")

    @api.model
    def _website_appointment_types_for_site(self, site, published_only=True):
        """Types visible on ``site``: unassigned or assigned to that website."""
        domain = [("active", "=", True)]
        if published_only:
            domain.append(("is_published", "=", True))
        if site:
            domain += [("website_id", "in", [False, site.id])]
        return self.sudo().search(domain)

    def _website_appointment_sync_menus(self):
        """Keep one 'Appointments' website menu per website with published types."""
        Menu = self.env["website.menu"].sudo()
        for site in self.env["website"].sudo().search([]):
            has_types = bool(self._website_appointment_types_for_site(site))
            menu = site.appointment_website_menu_id
            if has_types and not menu:
                menu = Menu.create(
                    {
                        "name": "Appointments",
                        "url": "/appointment",
                        "parent_id": site.menu_id.id,
                        "website_id": site.id,
                        "sequence": 60,
                    }
                )
                site.appointment_website_menu_id = menu.id
            elif not has_types and menu:
                site.appointment_website_menu_id = False
                menu.unlink()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._website_appointment_sync_menus()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {"is_published", "website_id", "active"} & set(vals):
            self._website_appointment_sync_menus()
        return res

    def unlink(self):
        res = super().unlink()
        self._website_appointment_sync_menus()
        return res

    def action_open_website(self):
        self.ensure_one()
        url = f"{self.get_base_url().rstrip('/')}/appointment/{self.id}"
        return {"type": "ir.actions.act_url", "url": url, "target": "self"}
