# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.http import request


class SurveySpreadsheetController(http.Controller):
    @http.route(
        '/survey/<model("survey.survey"):survey>/analyze-results',
        type="http",
        auth="user",
        methods=["POST"],
    )
    def survey_analyze_in_spreadsheet(self, survey, **kwargs):
        action = survey.action_survey_open_linked_spreadsheet()
        sheet_id = (action.get("params") or {}).get("spreadsheet_id")
        return request.redirect(f"/odoo/surveys/{survey.id}/spreadsheet/{sheet_id}")
