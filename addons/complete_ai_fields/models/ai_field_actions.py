# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Generic entry points on every model for the injected form button.

The button injected into a target model's form view calls
`action_complete_ai_generate` on the record with the configuration id in
`context['complete_ai_field_id']`. Implementing the method on `base` makes the
button work for any model without requiring it to inherit the mixin; the mixin
remains available for list-view actions on selected recordsets.
"""

from __future__ import annotations

from odoo import _, models
from odoo.exceptions import UserError


class BaseCompleteAiFieldActions(models.AbstractModel):
    _inherit = "base"

    def action_complete_ai_generate(self, config_id=None):
        """Generate the configured AI field for the current record."""
        self.ensure_one()
        config_id = config_id or self.env.context.get("complete_ai_field_id")
        configs = self.env["complete.ai.field"].sudo()._for_record(self, config_id=config_id)
        if not configs:
            raise UserError(_("No active AI field configuration applies to this record."))
        if len(configs) != 1:
            raise UserError(_("Select which AI field to generate when several apply."))
        return configs.action_open_generate(self)
