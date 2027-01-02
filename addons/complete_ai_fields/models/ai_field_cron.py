# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Cron entry point: fill empty AI fields once a day (opt-in per configuration)."""

from __future__ import annotations

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class CompleteAiFieldCron(models.Model):
    _inherit = "complete.ai.field"

    @api.model
    def _cron_generate_empty_fields(self, batch_size: int = 200):
        """Generate values for empty target fields of configurations that opt in.

        Only configurations with overwrite_mode = fill_empty and
        cron_enabled = True are processed. Records are read with sudo so the
        scheduled action works for the OdooBot user; failures are logged per
        record and never abort the run.
        """
        configs = self.sudo().search([("active", "=", True), ("cron_enabled", "=", True)])
        total_updated = 0
        for config in configs:
            if config.overwrite_mode != "fill_empty":
                _logger.info("AI Fields cron: skipping %s (policy is not fill_empty)", config.name)
                continue
            model = self._get_target_model(config.model_name)
            if model is None:
                continue
            domain = [(config.field_name, "=", False)]
            if config.company_id and "company_id" in model._fields:
                domain.append(("company_id", "in", [config.company_id.id, False]))
            records = model.sudo().search(domain, limit=batch_size)
            if not records:
                continue
            summary = (
                config.with_user(self.env.ref("base.user_root").sudo())
                .sudo()
                ._generate_for_records(records)
            )
            total_updated += summary["updated"]
            self.env["complete.ai.field.run"].sudo().create(
                {
                    "config_id": config.id,
                    "company_id": config.company_id.id or self.env.company.id,
                    "run_type": "scheduled",
                    "processed_count": summary["processed"],
                    "updated_count": summary["updated"],
                    "skipped_count": summary["skipped"],
                    "error_count": len(summary["errors"]),
                    "error_summary": "\n".join(
                        f"Record {e['id']}: {e['message']}" for e in summary["errors"][:50]
                    ),
                }
            )
        _logger.info("AI Fields cron: %s records updated", total_updated)
        return total_updated
