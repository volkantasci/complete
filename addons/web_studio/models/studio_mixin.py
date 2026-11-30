# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class StudioTrackingMixin(models.AbstractModel):
    """Automatically records Studio external identifiers on create/write."""

    _name = "studio.mixin"
    _description = "Studio Customization Tracking Mixin"

    def _should_record_studio_xmlid(self):
        return bool(self.env.context.get("studio")) and not bool(
            self.env.context.get("install_mode")
        )

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        if self._should_record_studio_xmlid():
            for rec in created:
                rec.create_studio_model_data(rec.display_name or rec._name)
        return created

    def write(self, vals):
        ok = super().write(vals)
        if self._should_record_studio_xmlid():
            for rec in self:
                rec.create_studio_model_data(rec.display_name or rec._name)
        return ok
