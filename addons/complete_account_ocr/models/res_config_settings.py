# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Accounting settings exposure for Complete Accounting OCR."""

from __future__ import annotations

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    complete_ocr_in_invoice_mode = fields.Selection(
        related="company_id.complete_ocr_in_invoice_mode",
        readonly=False,
    )
    complete_ocr_out_invoice_mode = fields.Selection(
        related="company_id.complete_ocr_out_invoice_mode",
        readonly=False,
    )
    complete_ocr_create_partner = fields.Boolean(
        related="company_id.complete_ocr_create_partner",
        readonly=False,
    )
