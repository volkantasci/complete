# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models

DEFAULT_RATING_LEVELS: tuple[tuple[int, str], ...] = (
    (1, "Needs improvement"),
    (2, "Meets expectations"),
    (3, "Exceeds expectations"),
    (4, "Strongly Exceed Expectations"),
)


class CompleteAppraisalScale(models.Model):
    _name = "hr.appraisal.note"
    _description = "Appraisal Evaluation Scale"
    _order = "sequence, id"

    name = fields.Char("Rating", required=True, translate=True)
    sequence = fields.Integer("Sequence", default=10)
    company_id = fields.Many2one(
        "res.company", "Company", default=lambda self: self.env.company, index=True
    )

    @api.model
    def _ensure_company_defaults(self, companies: models.Model) -> None:
        """Create standard 4-tier evaluation levels for any company lacking them."""
        vals_batch: list[dict] = []
        for comp in companies:
            existing = self.search_count([("company_id", "=", comp.id)])
            if existing:
                continue
            for seq, label in DEFAULT_RATING_LEVELS:
                vals_batch.append({"name": label, "sequence": seq, "company_id": comp.id})
        if vals_batch:
            self.create(vals_batch)
