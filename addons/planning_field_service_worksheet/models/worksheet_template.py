# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models

HOST_MODEL = "planning.slot"


class FieldServiceWorksheetTemplate(models.Model):
    _inherit = "worksheet.template"

    @api.model
    def _get_models_to_check_dict(self):  # register planning.slot host
        registry = {k: list(v) for k, v in super()._get_models_to_check_dict().items()}
        registry.setdefault(HOST_MODEL, []).append((HOST_MODEL, _("Intervention")))
        return registry
