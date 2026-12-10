# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

_DOC_MODEL = "documents.document"


class HubFleetVehicle(models.Model):
    _name = "fleet.vehicle"
    _inherit = ["fleet.vehicle", "documents.mixin"]

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = self.company_id or self.env.company
        return bool(company.documents_fleet_settings and company.documents_fleet_folder)

    def _get_document_folder(self) -> object:
        company = self.company_id or self.env.company
        return company.documents_fleet_folder

    def _get_document_owner(self) -> object:
        return self.env.user

    def _get_document_tags(self):
        company = self.company_id or self.env.company
        return company.documents_fleet_tags


class HubFleetDocument(models.Model):
    _inherit = _DOC_MODEL

    @api.model
    def get_details_panel_res_models(self) -> list:
        models_list = list(super().get_details_panel_res_models())
        if not any(row.get("model") == "fleet.vehicle" for row in models_list):
            rec = self.env["ir.model"].sudo().search([("model", "=", "fleet.vehicle")], limit=1)
            if rec:
                models_list.append({"model": "fleet.vehicle", "name": rec.name})
        return models_list
