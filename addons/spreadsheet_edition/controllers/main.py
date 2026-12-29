# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command, _, http
from odoo.addons.spreadsheet.controllers.main import SpreadsheetController
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.http.stream import content_disposition


def _apply_allowed_companies_from_cookie():
    raw_cids = request.httprequest.cookies.get("cids")
    if not raw_cids:
        return
    cids = []
    for chunk in raw_cids.replace("-", ",").split(","):
        chunk = chunk.strip()
        if chunk.isdigit():
            cids.append(int(chunk))
    if cids:
        request.update_context(allowed_company_ids=cids)


class SpreadsheetEditionController(SpreadsheetController):
    def _resolve_spreadsheet_record(self, res_model, res_id):
        if res_model not in request.env:
            raise request.not_found()
        model_cls = request.env.registry.get(res_model)
        if not model_cls or not issubclass(model_cls, request.env.registry["spreadsheet.mixin"]):
            raise request.not_found()
        record = request.env[res_model].browse(res_id).exists()
        if not record:
            raise request.not_found()
        return record

    @http.route(
        "/spreadsheet/<string:res_model>/<int:res_id>/dispatch",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
    )
    def dispatch_spreadsheet_data(self, res_model, res_id, message=None, access_token=None, **kw):
        _apply_allowed_companies_from_cookie()
        record = self._resolve_spreadsheet_record(res_model, res_id)
        if message is None:
            message = kw.get("data") or {}
        return bool(record._dispatch_spreadsheet_message(message, access_token=access_token))

    @http.route(
        [
            "/spreadsheet/data/<string:res_model>/<int:res_id>",
            "/spreadsheet/data/<string:res_model>/<int:res_id>/<string:access_token>",
        ],
        type="http",
        auth="public",
        methods=["GET"],
    )
    def get_spreadsheet_data(self, res_model, res_id, access_token=None, **kw):
        _apply_allowed_companies_from_cookie()
        record = self._resolve_spreadsheet_record(res_model, res_id)
        active_name = record._active_name
        if active_name and not record.sudo().with_context(active_test=False)[active_name]:
            raise request.not_found()
        body = record._get_serialized_spreadsheet_data_body(access_token=access_token)
        raw_bytes = body.encode("utf-8")
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(raw_bytes))),
            ("Cache-Control", "no-store"),
        ]
        return request.make_response(raw_bytes, headers=headers)

    @http.route(
        "/spreadsheet/xlsx",
        type="http",
        auth="user",
        methods=["POST"],
        readonly=True,
    )
    def get_xlsx_file(self, zip_name="spreadsheet.xlsx", files=None, datasources=None, **kw):
        if not request.env.user.has_group("base.group_allow_export"):
            raise AccessError(
                _("You do not have export permissions to download spreadsheet files.")
            )
        if hasattr(files, "read"):
            raw_files = files.read().decode("utf-8")
        else:
            raw_files = files or "[]"
        parsed_files = json.loads(raw_files)

        if datasources:
            raw_ds = (
                datasources.read().decode("utf-8")
                if hasattr(datasources, "read")
                else datasources
            )
            try:
                parsed_ds = json.loads(raw_ds)
                if parsed_ds:
                    self._log_spreadsheet_export("download", request.env.uid, parsed_ds)
            except Exception:
                pass

        archive = request.env["spreadsheet.mixin"]._zip_xslx_files(parsed_files)
        filename = zip_name if str(zip_name).endswith(".xlsx") else f"{zip_name}.xlsx"
        headers = [
            (
                "Content-Type",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            ("Content-Disposition", content_disposition(filename)),
            ("Content-Length", str(len(archive))),
        ]
        return request.make_response(archive, headers=headers)

    @http.route(
        "/spreadsheet/<string:res_model>/<int:res_id>/upload_image",
        type="http",
        auth="user",
        methods=["POST"],
    )
    def image_upload(self, res_model, res_id, image=None, **kw):
        record = self._resolve_spreadsheet_record(res_model, res_id)
        record.check_access("write")
        upload = (
            image
            or request.httprequest.files.get("image")
            or request.httprequest.files.get("file")
        )
        if not upload:
            return request.make_json_response({"error": "Missing image payload"}, status=400)
        raw_bytes = upload.read() if hasattr(upload, "read") else bytes(upload)
        fname = getattr(upload, "filename", None) or "spreadsheet_image.png"
        mimetype = getattr(upload, "mimetype", None) or "image/png"
        attachment = request.env["ir.attachment"].create(
            {
                "name": fname,
                "raw": raw_bytes,
                "mimetype": mimetype,
            }
        )
        token = attachment.generate_access_token()[0]
        record.sudo().write({"spreadsheet_image_ids": [Command.link(attachment.id)]})
        return request.make_json_response(
            {
                "id": attachment.id,
                "url": f"/web/image/{attachment.id}?access_token={token}",
            }
        )
