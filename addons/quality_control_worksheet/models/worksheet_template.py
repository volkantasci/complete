# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models

QC_HOST_MODEL = "quality.check"


class QcWsTemplate(models.Model):
    _inherit = "worksheet.template"

    @api.model
    def _get_models_to_check_dict(self):
        registry = {k: list(v) for k, v in super()._get_models_to_check_dict().items()}
        registry.setdefault(QC_HOST_MODEL, []).extend(
            (
                (QC_HOST_MODEL, _("Quality Check")),
                ("quality.point", _("Quality Control Point")),
            )
        )
        return registry
