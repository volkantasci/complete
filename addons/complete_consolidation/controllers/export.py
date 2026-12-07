# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import re

import xlsxwriter
from odoo.http import Controller, request, route


class ConsolidationExportController(Controller):
    def _load_report_payload(self, report_id, options_json):
        opts = json.loads(options_json) if options_json else {}
        cids = opts.get("selected_company_ids")
        env = request.env
        if cids:
            allowed = [cid for cid in cids if cid in env.user.company_ids.ids]
            if allowed:
                env = env(context={**env.context, "allowed_company_ids": allowed})
        report = env["account.report"].browse(int(report_id))
        report.check_access("read")
        return report, report.get_report_information(opts)

    @route(
        "/complete_consolidation/export/xlsx",
        type="http",
        auth="user",
        methods=["GET", "POST"],
        csrf=False,
    )
    def export_xlsx(self, report_id, options=None, **_kwargs):
        report, payload = self._load_report_payload(report_id, options)
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet((report.name or "Report")[:31])

        fmt_title = wb.add_format({"bold": True, "font_size": 14})
        fmt_sub = wb.add_format({"font_color": "#6C757D", "font_size": 10})
        fmt_hdr = wb.add_format(
            {"bold": True, "align": "center", "border": 1, "bg_color": "#F8F9FA"}
        )
        fmt_subhdr = wb.add_format({"bold": True, "align": "right", "bottom": 1})
        fmt_section = wb.add_format({"bold": True, "bg_color": "#DDE1E6"})
        fmt_total = wb.add_format({"bold": True, "top": 1, "bottom": 2, "num_format": "#,##0.00"})
        fmt_total_lbl = wb.add_format({"bold": True, "top": 1, "bottom": 2})
        fmt_num = wb.add_format({"num_format": "#,##0.00"})
        fmt_neg = wb.add_format({"num_format": "#,##0.00", "font_color": "#DC3545"})
        fmt_txt = wb.add_format({})

        ws.set_column(0, 0, 42)
        ws.write(0, 0, report.name, fmt_title)
        ws.write(1, 0, payload["options"].get("company_names_label", ""), fmt_sub)
        ws.write(2, 0, payload["options"].get("date", {}).get("string", ""), fmt_sub)

        row_idx = 4
        if payload["column_headers"]:
            col_cursor = 1
            for h in payload["column_headers"]:
                span = h.get("colspan", 1)
                if span > 1:
                    ws.merge_range(
                        row_idx, col_cursor, row_idx, col_cursor + span - 1, h["label"], fmt_hdr
                    )
                else:
                    ws.write(row_idx, col_cursor, h["label"], fmt_hdr)
                col_cursor += span
            row_idx += 1

        for c_idx, sh in enumerate(payload["column_subheaders"], start=1):
            ws.write(row_idx, c_idx, sh["label"], fmt_subhdr)
            ws.set_column(c_idx, c_idx, 18)
        row_idx += 1

        n_cols = len(payload["column_subheaders"])
        for line in payload["lines"]:
            indent = "  " * max(0, line.get("level", 0))
            rtype = line.get("row_type")
            if rtype == "section":
                ws.write(row_idx, 0, line["name"], fmt_section)
                for c_idx in range(1, n_cols + 1):
                    ws.write(row_idx, c_idx, "", fmt_section)
            else:
                is_bold = rtype in ("total", "subtotal", "band_total", "sub_header")
                ws.write(
                    row_idx, 0, f"{indent}{line['name']}", fmt_total_lbl if is_bold else fmt_txt
                )
                for c_idx, cell in enumerate(line.get("columns", []), start=1):
                    val = cell.get("value")
                    if val is None:
                        ws.write(row_idx, c_idx, cell.get("formatted", ""), fmt_txt)
                    elif is_bold:
                        ws.write_number(row_idx, c_idx, val, fmt_total)
                    else:
                        ws.write_number(row_idx, c_idx, val, fmt_neg if val < 0 else fmt_num)
            row_idx += 1

        wb.close()
        buf.seek(0)
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", report.name or "report")
        return request.make_response(
            buf.read(),
            headers=[
                (
                    "Content-Type",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
                ("Content-Disposition", f'attachment; filename="{safe_name}.xlsx"'),
            ],
        )

    @route(
        "/complete_consolidation/export/pdf",
        type="http",
        auth="user",
        methods=["GET", "POST"],
        csrf=False,
    )
    def export_pdf(self, report_id, options=None, **_kwargs):
        report, payload = self._load_report_payload(report_id, options)
        pdf_action = request.env.ref("complete_consolidation.action_report_consolidation_pdf")
        pdf_bytes, _ext = pdf_action._render_qweb_pdf(
            pdf_action.report_name,
            res_ids=report.ids,
            data={"payload": payload},
        )
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", report.name or "report")
        return request.make_response(
            pdf_bytes,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", f'attachment; filename="{safe_name}.pdf"'),
            ],
        )
