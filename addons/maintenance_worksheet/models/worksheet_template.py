# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models

MAINT_HOST_MODEL = "maintenance.request"


class MaintWsTemplate(models.Model):
    _inherit = "worksheet.template"

    @api.model
    def _get_models_to_check_dict(self):
        registry = {k: list(v) for k, v in super()._get_models_to_check_dict().items()}
        registry.setdefault(MAINT_HOST_MODEL, []).append(
            (MAINT_HOST_MODEL, _("Maintenance Request"))
        )
        return registry
