# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml.builder import E
from odoo import api, models
from odoo.exceptions import UserError


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def _get_default_map_view(self):
        """Return a default <map> view architecture when the model defines partner_id."""
        if "partner_id" not in self._fields:
            raise UserError(
                self.env._(
                    "Model '%s' lacks a partner field required to generate a default map view.",
                    self._name,
                )
            )
        return E.map(res_partner="partner_id")
