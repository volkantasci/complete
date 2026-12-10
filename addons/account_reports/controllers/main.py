# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import re
import zipfile
from urllib.parse import quote

from odoo.http import Controller, request, route

from ..models.exceptions import AccountReportFileDownloadException


def content_disposition(filename: str) -> str:
    safe_ascii = re.sub(r"[^A-Za-z0-9._ -]+", "_", filename or "report.bin").strip() or "report.bin"
    return (
        f"attachment; filename=\"{safe_ascii}\"; filename*=UTF-8''{quote(filename or 'report.bin')}"
    )


MIME_BY_TYPE = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv;charset=utf-8",
    "txt": "text/plain;charset=utf-8",
    "xml": "application/xml",
    "zip": "application/zip",
}
ALLOWED_GENERATORS = {
    "export_to_pdf",
    "export_to_xlsx",
    "generate_csv_export",
    "export_accounts_coverage_xlsx",
}


class AccountReportsController(Controller):
    @route("/account_reports", type="http", auth="user", methods=["POST"], csrf=False)
    def download_report(self, options=None, file_generator="export_to_pdf", token=None, **kwargs):
        parsed = json.loads(options) if isinstance(options, str) and options else (options or {})
        cids = parsed.get("company_ids")
        env = request.env
        if isinstance(cids, list) and cids:
            valid = [int(cid) for cid in cids if int(cid) in env.user.company_ids.ids]
            if valid:
                env = env(context={**env.context, "allowed_company_ids": valid})
        report_id = int(parsed.get("report_id") or kwargs.get("report_id") or 0)
        report = env["account.report"].browse(report_id).exists()
        if not report:
            return request.make_response(
                json.dumps({"error": "Report not found."}),
                status=404,
                headers=[("Content-Type", "application/json")],
            )
        if file_generator not in ALLOWED_GENERATORS:
            return request.make_response(
                json.dumps({"error": "Unsupported export generator."}),
                status=400,
                headers=[("Content-Type", "application/json")],
            )
        try:
            generated = getattr(report, file_generator)(parsed)
        except AccountReportFileDownloadException as exc:
            return request.make_response(
                json.dumps(exc.to_payload()),
                status=422,
                headers=[("Content-Type", "application/json")],
            )
        raw = generated.get("file_content") or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        mime = MIME_BY_TYPE.get(generated.get("file_type"), "application/octet-stream")
        fname = generated.get("file_name") or "report.bin"
        resp = request.make_response(
            raw,
            headers=[
                ("Content-Type", mime),
                ("Content-Length", str(len(raw))),
                ("Content-Disposition", content_disposition(fname)),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        if token:
            resp.set_cookie("fileToken", token)
        return resp

    @route(
        "/account_reports/download_attachments/<string:attachments>",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def download_attachments(self, attachments, **kwargs):
        ids = [int(seg) for seg in (attachments or "").split(",") if seg.strip().isdigit()]
        recs = request.env["ir.attachment"].browse(ids).exists()
        if not recs:
            return request.not_found()
        recs.check_access("read")
        if len(recs) == 1:
            data = recs.raw or b""
            return request.make_response(
                data,
                headers=[
                    ("Content-Type", recs.mimetype or "application/octet-stream"),
                    ("Content-Length", str(len(data))),
                    ("Content-Disposition", content_disposition(recs.name or "attachment")),
                ],
            )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for idx, att in enumerate(recs, start=1):
                arcname = att.name or f"statement_{idx}.pdf"
                zf.writestr(arcname, att.raw or b"")
        payload = buf.getvalue()
        return request.make_response(
            payload,
            headers=[
                ("Content-Type", "application/zip"),
                ("Content-Length", str(len(payload))),
                ("Content-Disposition", content_disposition("attachments.zip")),
            ],
        )
