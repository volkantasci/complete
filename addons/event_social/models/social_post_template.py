# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class SocialPostTemplateEventCleanup(models.Model):
    _inherit = "social.post.template"

    def unlink(self):
        ref_tokens = [f"{self._name},{rec_id}" for rec_id in self.ids]
        outcome = super().unlink()
        if ref_tokens:
            for target_model in ("event.mail", "event.type.mail"):
                orphans = self.env[target_model].sudo().search([("template_ref", "in", ref_tokens)])
                if orphans:
                    orphans.unlink()
        return outcome
