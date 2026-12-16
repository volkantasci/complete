# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
import re

from odoo.http import Controller, request, route  #


def _content_disposition(filename):  #
    safe_ascii = re.sub(r"[^A-Za-z0-9._ -]+", "_", filename or "payslips.pdf")  #
    return f'inline; filename="{safe_ascii}"'  #


class HrPayrollController(Controller):  #
    @route("/print/payslips", type="http", auth="user", methods=["GET"])  #
    def print_payslips(self, list_ids=None, **kwargs):  #
        raw_ids = list_ids or request.httprequest.args.get("list_ids") or ""  #
        if isinstance(raw_ids, (list, tuple)):  #
            ids = [int(value) for value in raw_ids if str(value).isdigit()]  #
        else:
            raw_ids = str(raw_ids)
            if raw_ids.startswith("["):
                try:
                    ids = [int(value) for value in json.loads(raw_ids)]  #
                except (ValueError, TypeError):  #
                    ids = []
            else:
                ids = [
                    int(part) for part in raw_ids.split(",") if part.strip().isdigit()  #
                ]
        slips = request.env["hr.payslip"].browse(ids).exists()  #
        if not slips:
            return request.not_found()
        slips.check_access("read")
        report = request.env.ref("hr_payroll.action_report_payslip")  #
        pdf_content = report._render_qweb_pdf(  #
            "hr_payroll.action_report_payslip", res_ids=slips.ids  #
        )[0]
        return request.make_response(
            pdf_content,
            headers=[
                ("Content-Type", "application/pdf"),  #
                ("Content-Length", str(len(pdf_content))),  #
                ("Content-Disposition", _content_disposition("payslips.pdf")),  #
                ("X-Content-Type-Options", "nosniff"),  #
            ],
        )

    @route(
        "/hr_payroll/dashboard/warnings",  #
        type="http",
        auth="user",
        methods=["GET", "POST"],
        csrf=False,
    )
    def dashboard_warnings(self, **kwargs):  #
        cards = request.env["hr.payroll.warning"].get_payroll_dashboard_warning_cards()  #
        payload = json.dumps(cards, default=str)  #
        return request.make_response(
            payload,
            headers=[
                ("Content-Type", "application/json; charset=utf-8"),  #
                ("X-Content-Type-Options", "nosniff"),  #
            ],
        )
