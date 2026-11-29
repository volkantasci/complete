# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Batch PDF/image upload and OCR dispatch wizard for vendor bills and invoices."""

from __future__ import annotations

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteAccountOcrUploadWizard(models.TransientModel):
    _name = "complete.account.ocr.upload.wizard"
    _description = "Upload & Digitize Invoices (OCR)"

    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    move_type = fields.Selection(
        selection=[
            ("in_invoice", "Vendor Bill"),
            ("in_refund", "Vendor Credit Note"),
            ("out_invoice", "Customer Invoice"),
            ("out_refund", "Customer Credit Note"),
        ],
        string="Document Type",
        default="in_invoice",
        required=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Journal",
        compute="_compute_journal_id",
        store=True,
        readonly=False,
        domain="[('company_id', '=', company_id), ('type', 'in', ('purchase', 'sale'))]",
    )
    attachment_ids = fields.Many2many(
        "ir.attachment",
        string="PDF / Image Documents",
        required=True,
    )
    auto_digitize = fields.Boolean(
        string="Start OCR Immediately",
        default=True,
    )

    @api.depends("move_type", "company_id")
    def _compute_journal_id(self):
        for wizard in self:
            journal_type = (
                "purchase" if wizard.move_type in ("in_invoice", "in_refund") else "sale"
            )
            wizard.journal_id = self.env["account.journal"].search(
                [("company_id", "=", wizard.company_id.id), ("type", "=", journal_type)],
                limit=1,
            )

    def action_upload_and_digitize(self):
        """Create one draft invoice/bill per uploaded file and optionally start OCR."""
        self.ensure_one()
        if not self.attachment_ids:
            raise UserError(_("Please upload at least one PDF or image file."))

        moves = self.env["account.move"]
        for att in self.attachment_ids:
            move_vals = {
                "move_type": self.move_type,
                "company_id": self.company_id.id,
            }
            if self.journal_id:
                move_vals["journal_id"] = self.journal_id.id
            move = self.env["account.move"].create(move_vals)
            att.copy({"res_model": "account.move", "res_id": move.id})
            if self.auto_digitize:
                move.action_ocr_digitize()
            moves |= move

        if len(moves) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("Digitized Document"),
                "res_model": "account.move",
                "res_id": moves.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Digitized Documents"),
            "res_model": "account.move",
            "domain": [("id", "in", moves.ids)],
            "view_mode": "list,form",
            "target": "current",
        }
