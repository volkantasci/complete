# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.http.stream import content_disposition

from ..models.studio_export import build_studio_export_zip


class WebStudioExportController(http.Controller):
    @http.route("/web_studio/export", type="http", auth="user", methods=["GET", "POST"])
    def export_customizations(self, active_id=None, **kwargs):
        if not request.env.is_system():
            raise AccessError(_("Only System Administrators can export Studio customizations."))
        wizard_model = request.env["studio.export.wizard"].sudo()
        wizard = (
            wizard_model.browse(int(active_id)).exists()
            if active_id and str(active_id).isdigit()
            else wizard_model.create({})
        )
        zip_bytes = build_studio_export_zip(request.env, wizard)
        return request.make_response(
            zip_bytes,
            headers=[
                ("Content-Type", "application/zip"),
                ("Content-Disposition", content_disposition("customizations.zip")),
            ],
        )
