# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io

import xlsxwriter
from odoo.exceptions import AccessError
from odoo.http import Controller, request, route

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class AccountBaseImportController(Controller):
    def _build_asset_template(self, company):
        buf = io.BytesIO()
        workbook = xlsxwriter.Workbook(buf, {"in_memory": True})
        header_fmt = workbook.add_format({"bold": True, "bg_color": "#E4E7EC", "border": 1})
        assets_sheet = workbook.add_worksheet("Assets")
        asset_headers = [
            "Name",
            "Code",
            "Purchase Value",
            "Salvage Value",
            "Depreciation Base",
            "Already Depreciated",
            "Date Start",
            "Asset Profile",
            "Partner",
            "Method",
            "Duration (Months)",
            "Periodicity",
            "Method Time",
            "Degressive Factor",
        ]
        for index, label in enumerate(asset_headers):
            assets_sheet.write(0, index, label, header_fmt)
            assets_sheet.set_column(index, index, max(16, len(label) + 4))
        assets_sheet.freeze_panes(1, 0)
        profile_sheet = workbook.add_worksheet("Depreciation Models")
        profile_headers = [
            "Name",
            "Asset Account",
            "Depreciation Account",
            "Expense Account",
            "Journal",
            "Method",
            "Duration (Months)",
            "Periodicity",
            "Method Time",
            "Degressive Factor",
            "Salvage Value",
            "Prorata",
            "Open Asset",
            "Asset Product Item",
        ]
        for index, label in enumerate(profile_headers):
            profile_sheet.write(0, index, label, header_fmt)
            profile_sheet.set_column(index, index, max(16, len(label) + 4))
        profile_sheet.freeze_panes(1, 0)
        workbook.close()
        return buf.getvalue()

    @route(
        [
            "/web/binary/download_asset_template",
            "/web/binary/download_asset_template/<int:company_id>",
        ],
        type="http",
        auth="user",
        methods=["GET"],
    )
    def download_asset_template(self, company_id=None, **kwargs):
        user = request.env.user
        if not user.has_group("account.group_account_user"):
            raise AccessError("You cannot download the asset import template.")
        company = request.env["res.company"].browse(int(company_id or 0)).exists()
        if not company:
            company = request.env.company
        if company not in user.company_ids:
            raise AccessError("You cannot access this company.")
        content = self._build_asset_template(company)
        return request.make_response(
            content,
            headers=[
                (
                    "Content-Type",
                    XLSX_MIME,
                ),
                ("Content-Length", str(len(content))),
                (
                    "Content-Disposition",
                    'attachment; filename="asset_import_template.xlsx"',
                ),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
