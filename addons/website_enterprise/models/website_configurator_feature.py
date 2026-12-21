# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class WebsiteConfiguratorFeature(models.Model):
    _inherit = "website.configurator.feature"

    @api.model
    def _ensure_enterprise_features(self):
        features = [
            {
                "xml_id": "website_enterprise.feature_module_appointment",
                "values": {
                    "name": "Appointment",
                    "description": "Schedule customer meetings online",
                    "sequence": 14,
                    "icon": "calendar_month",
                    "feature_url": "/appointment",
                },
                "module_name": "appointment",
                "fallback_view": "website_enterprise.appointment_fallback_page",
            },
            {
                "xml_id": "website_enterprise.feature_module_helpdesk",
                "values": {
                    "name": "Helpdesk",
                    "description": "Open a public support center",
                    "sequence": 15,
                    "icon": "support_agent",
                    "feature_url": "/helpdesk",
                },
                "module_name": "website_helpdesk",
                "fallback_view": "website_enterprise.helpdesk_fallback_page",
            },
        ]
        Feature = self.env["website.configurator.feature"].sudo()
        module_model = self.env["ir.module.module"].sudo()
        for feature in features:
            module = module_model.search(
                [("name", "=", feature["module_name"])], limit=1
            )
            vals = dict(feature["values"])
            if module:
                vals.update(module_id=module.id, page_view_id=False)
            else:
                vals.update(
                    module_id=False,
                    page_view_id=self.env.ref(feature["fallback_view"]).id,
                )
            record = self.env.ref(feature["xml_id"], raise_if_not_found=False)
            if record:
                record.write(vals)
            else:
                record = Feature.create(vals)
                self.env["ir.model.data"].sudo()._update_xmlids([
                    {
                        "xml_id": feature["xml_id"],
                        "record": record,
                        "noupdate": False,
                    }
                ])
