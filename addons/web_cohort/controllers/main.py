# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import re

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import osutil
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import UnprocessableEntity

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def _format_pct_text(raw_pct):
    if raw_pct in ("", "-", None):
        return "-"
    num = float(raw_pct)
    if abs(num - round(num)) < 1e-6:
        return f"{int(round(num))}%"
    return f"{num:.1f}%"


class WebCohort(http.Controller):
    @http.route("/web/cohort/export", type="http", auth="user", readonly=True)
    def export_xls(self, data, **kw):
        import xlsxwriter  # noqa: PLC0415

        payload = json.load(data) if isinstance(data, FileStorage) else json.loads(data)
        if not payload or not isinstance(payload, dict):
            raise UnprocessableEntity(request.env._("No cohort report payload to export."))

        title = str(payload.get("title") or "Cohort").strip() or "Cohort"
        model_name = str(payload.get("model") or "model").strip()
        interval_label = str(payload.get("interval_string") or "")
        measure_label = str(payload.get("measure_string") or "Count")
        start_label = str(payload.get("date_start_string") or "Start")
        stop_label = str(payload.get("date_stop_string") or "Stop")
        timeline = payload.get("timeline") or "forward"
        report = payload.get("report") or {}
        rows = report.get("rows") or []
        avg = report.get("avg") or {}

        visible_cols = 0
        if rows:
            first_cols = rows[0].get("columns") or []
            visible_cols = sum(1 for c in first_cols if c.get("percentage") != "")
        visible_cols = max(1, visible_cols)

        sheet_name = INVALID_SHEET_CHARS.sub(" ", title)[:31].strip() or "Cohort"
        stream = io.BytesIO()
        wb = xlsxwriter.Workbook(stream, {"in_memory": True})
        ws = wb.add_worksheet(sheet_name)

        hdr_fmt = wb.add_format(
            {
                "bold": True,
                "align": "center",
                "valign": "vcenter",
                "bg_color": "#E0E0E0",
                "border": 1,
            }
        )
        cell_fmt = wb.add_format({"align": "center", "valign": "vcenter", "border": 1})
        footer_fmt = wb.add_format(
            {
                "bold": True,
                "align": "center",
                "valign": "vcenter",
                "bg_color": "#E0E0E0",
                "border": 1,
            }
        )

        ws.set_column(0, 1, 15)
        ws.set_column(2, 2 + visible_cols - 1, 11)

        # Two-row header
        ws.merge_range(0, 0, 1, 0, start_label, hdr_fmt)
        ws.merge_range(0, 1, 1, 1, measure_label, hdr_fmt)
        span_title = f"{stop_label} - By {interval_label}" if interval_label else stop_label
        if visible_cols > 1:
            ws.merge_range(0, 2, 0, 2 + visible_cols - 1, span_title, hdr_fmt)
        else:
            ws.write(0, 2, span_title, hdr_fmt)

        for idx in range(visible_cols):
            if timeline == "backward":
                offset_val = idx - 15
                offset_txt = str(offset_val)
            else:
                offset_txt = f"+{idx}"
            ws.write(1, 2 + idx, offset_txt, hdr_fmt)

        # Data rows
        row_cursor = 2
        for row in rows:
            ws.write(row_cursor, 0, row.get("date") or "", cell_fmt)
            ws.write(row_cursor, 1, row.get("value", 0), cell_fmt)
            row_cols = row.get("columns") or []
            for idx in range(visible_cols):
                c = row_cols[idx] if idx < len(row_cols) else {}
                ws.write(row_cursor, 2 + idx, _format_pct_text(c.get("percentage")), cell_fmt)
            row_cursor += 1

        # Average footer row
        ws.write(row_cursor, 0, request.env._("Average"), footer_fmt)
        ws.write(row_cursor, 1, avg.get("avg_value", 0), footer_fmt)
        col_avgs = avg.get("columns_avg") or {}
        for idx in range(visible_cols):
            ca = col_avgs.get(str(idx)) or col_avgs.get(idx) or {}
            txt = _format_pct_text(ca.get("percentage")) if ca.get("count") else "-"
            ws.write(row_cursor, 2 + idx, txt, footer_fmt)

        wb.close()
        raw_bytes = stream.getvalue()
        filename = osutil.clean_filename(f"Cohort {title} ({model_name}).xlsx")
        headers = [
            (
                "Content-Type",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            ("Content-Disposition", content_disposition(filename)),
            ("Content-Length", str(len(raw_bytes))),
        ]
        return request.make_response(raw_bytes, headers=headers)
