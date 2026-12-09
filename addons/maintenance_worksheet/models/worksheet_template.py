# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models


class MaintWsTemplate(models.Model):
    _inherit = "worksheet.template"

    @api.model
    def _get_models_to_check_dict(self):
        mapping = dict(super()._get_models_to_check_dict())
        entries = list(mapping.get("maintenance.request", ()))
        entries.append(("maintenance.request", _("Maintenance Request")))
        mapping["maintenance.request"] = entries
        return mapping
