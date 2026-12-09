# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models


class QcWsTemplate(models.Model):
    _inherit = "worksheet.template"

    @api.model
    def _get_models_to_check_dict(self):
        mapping = dict(super()._get_models_to_check_dict())
        entries = list(mapping.get("quality.check", ()))
        entries.extend(
            [
                ("quality.check", _("Quality Check")),
                ("quality.point", _("Quality Control Point")),
            ]
        )
        mapping["quality.check"] = entries
        return mapping
