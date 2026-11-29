# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Planning roles for shift and resource scheduling."""

from __future__ import annotations

from odoo import fields, models


class CompletePlanningRole(models.Model):
    _name = "complete.planning.role"
    _description = "Planning Role"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string="Color Index", default=1)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        help="Leave empty to share this role across all companies.",
    )
