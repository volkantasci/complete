# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountMoveSend(models.AbstractModel):
    _inherit = "account.move.send"

    def _generate_and_send_invoices(
        self,
        moves,
        from_cron=False,
        allow_raising=True,
        allow_fallback_pdf=False,
        **custom_settings,
    ):
        res = super()._generate_and_send_invoices(
            moves,
            from_cron=from_cron,
            allow_raising=allow_raising,
            allow_fallback_pdf=allow_fallback_pdf,
            **custom_settings,
        )
        self._inter_company_mirror_invoice_pdfs(moves)
        return res

    def _inter_company_mirror_invoice_pdfs(self, moves):
        """Copy the source invoice PDF onto each auto-generated mirrored bill."""
        if not moves:
            return
        env_su = self.env(su=True)
        Move = env_su["account.move"]
        source_moves = Move.browse(moves.ids).exists().filtered(
            lambda move: move.invoice_pdf_report_id or move.message_main_attachment_id
        )
        if not source_moves:
            return
        mirrored_bills = Move.search(
            [
                ("auto_invoice_id", "in", source_moves.ids),
                ("auto_generated", "=", True),
            ]
        )
        if not mirrored_bills:
            return
        Attachment = env_su["ir.attachment"]
        for source in source_moves:
            source_attachment = source.invoice_pdf_report_id or source.message_main_attachment_id
            if not source_attachment or source_attachment.mimetype != "application/pdf":
                continue
            pdf_raw = source_attachment.raw
            if not pdf_raw:
                continue
            safe_name = (source.name or f"invoice-{source.id}").replace("/", "_")
            for bill in mirrored_bills.filtered(
                lambda bill, src=source: bill.auto_invoice_id == src
            ):
                if bill.message_main_attachment_id:
                    continue
                new_attachment = Attachment.create(
                    {
                        "name": f"{safe_name}.pdf",
                        "type": "binary",
                        "raw": pdf_raw,
                        "res_model": "account.move",
                        "res_id": bill.id,
                        "mimetype": "application/pdf",
                    }
                )
                bill.with_company(bill.company_id).write(
                    {"message_main_attachment_id": new_attachment.id}
                )
