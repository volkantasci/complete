# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import date, datetime

from odoo import Command
from odoo.tests import HttpCase, tagged

_SURVEY_MODEL = "survey.survey"
_QUESTION_MODEL = "survey.question"
_INPUT_MODEL = "survey.user_input"
_LINE_MODEL = "survey.user_input.line"
_PARAM_KEY = "documents_spreadsheet_survey.survey_folder"


@tagged("post_install", "-at_install")
class TestDocumentsSpreadsheetSurvey(HttpCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.respondent = cls.env["res.partner"].create(
            {"name": "Mina Patel", "email": "mina.p@example.invalid"}
        )
        cls.survey = cls.env[_SURVEY_MODEL].create(
            {
                "title": "Customer Readiness Check",
                "access_mode": "token",
                "users_login_required": True,
                "scoring_type": "scoring_without_answers",
                "scoring_success_min": 50.0,
                "is_attempts_limited": True,
                "attempts_limit": 3,
            }
        )
        cls.q_choice = cls.env[_QUESTION_MODEL].create(
            {
                "survey_id": cls.survey.id,
                "sequence": 1,
                "title": "Primary Channel",
                "question_type": "simple_choice",
                "comments_allowed": True,
                "comment_count_as_answer": False,
                "suggested_answer_ids": [
                    Command.create({"value": "Portal", "answer_score": 10.0}),
                    Command.create({"value": "Email", "answer_score": 5.0}),
                ],
            }
        )
        cls.q_matrix = cls.env[_QUESTION_MODEL].create(
            {
                "survey_id": cls.survey.id,
                "sequence": 2,
                "title": "Service Rating",
                "question_type": "matrix",
                "matrix_subtype": "simple",
                "suggested_answer_ids": [
                    Command.create({"value": "High"}),
                    Command.create({"value": "Medium"}),
                ],
                "matrix_row_ids": [
                    Command.create({"value": "Speed"}),
                    Command.create({"value": "Clarity"}),
                ],
            }
        )
        cls.q_text = cls.env[_QUESTION_MODEL].create(
            {
                "survey_id": cls.survey.id,
                "sequence": 3,
                "title": "Headline Note",
                "question_type": "char_box",
            }
        )
        cls.q_date = cls.env[_QUESTION_MODEL].create(
            {
                "survey_id": cls.survey.id,
                "sequence": 4,
                "title": "Target Launch",
                "question_type": "date",
            }
        )
        cls.submission = cls.env[_INPUT_MODEL].create(
            {
                "survey_id": cls.survey.id,
                "partner_id": cls.respondent.id,
                "state": "done",
                "start_datetime": datetime(2026, 11, 20, 9, 0, 0),
                "end_datetime": datetime(2026, 11, 20, 9, 15, 0),
            }
        )
        ans_portal = cls.q_choice.suggested_answer_ids.filtered(lambda a: a.value == "Portal")[:1]
        col_high = cls.q_matrix.suggested_answer_ids.filtered(lambda a: a.value == "High")[:1]
        row_speed = cls.q_matrix.matrix_row_ids.filtered(lambda r: r.value == "Speed")[:1]
        row_clarity = cls.q_matrix.matrix_row_ids.filtered(lambda r: r.value == "Clarity")[:1]
        cls.env[_LINE_MODEL].create(
            [
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_choice.id,
                    "answer_type": "suggestion",
                    "suggested_answer_id": ans_portal.id,
                },
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_choice.id,
                    "answer_type": "char_box",
                    "value_char_box": "Smooth setup",
                },
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_matrix.id,
                    "answer_type": "suggestion",
                    "matrix_row_id": row_speed.id,
                    "suggested_answer_id": col_high.id,
                },
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_matrix.id,
                    "answer_type": "suggestion",
                    "matrix_row_id": row_clarity.id,
                    "suggested_answer_id": col_high.id,
                },
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_text.id,
                    "answer_type": "char_box",
                    "value_char_box": "Ready for Q1",
                },
                {
                    "user_input_id": cls.submission.id,
                    "question_id": cls.q_date.id,
                    "answer_type": "date",
                    "value_date": date(2027, 1, 15),
                },
            ]
        )

    def test_a10_survey_live_spreadsheet_and_batch_rpc(self) -> None:
        mod = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "documents_spreadsheet_survey")])
        )
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.application)

        action = self.survey.action_survey_open_linked_spreadsheet()
        self.assertEqual(action["tag"], "action_open_spreadsheet")
        linked = self.survey.spreadsheet_document_id
        self.assertTrue(linked)
        self.assertEqual(linked.id, action["params"]["spreadsheet_id"])
        self.assertEqual(linked.name, f"Customer Readiness Check (#{self.survey.id})")
        self.assertEqual(linked.folder_id.access_internal, "none")
        self.assertEqual(linked.folder_id.access_via_link, "none")
        self.assertFalse(linked.folder_id.owner_id)
        param_id = int(self.env["ir.config_parameter"].sudo().get_str(_PARAM_KEY, "0"))
        self.assertEqual(linked.folder_id.id, param_id)

        grant = linked.access_ids.filtered(lambda g: g.partner_id == self.env.user.partner_id)
        self.assertEqual(grant.role, "edit")
        wb = json.loads(linked.spreadsheet_data)
        sheet = wb["sheets"][0]
        self.assertEqual(sheet["cells"]["A1"], f"=ODOO.SURVEY({self.survey.id})")
        self.assertEqual(sheet["panes"]["ySplit"], 1)
        self.assertEqual(sheet["tables"][0]["config"]["styleId"], "TableStyleMedium5")

        # Archiving linked sheet and reopening restores the exact same document
        linked.action_archive()
        reopen = self.survey.action_survey_open_linked_spreadsheet()
        self.assertEqual(reopen["params"]["spreadsheet_id"], linked.id)
        self.assertTrue(linked.active)

        # Evaluate batched RPC payload including missing survey isolation
        batch = self.env[_SURVEY_MODEL].get_survey_results_for_spreadsheet(
            [self.survey.id, 9999999]
        )
        self.assertEqual(len(batch), 2)
        payload, err_item = batch
        self.assertIn("__error__", err_item)
        headers = payload["values"][0]
        self.assertIn("Timestamp", headers)
        self.assertIn("Participant", headers)
        self.assertIn("Status", headers)
        self.assertIn("Attempts", headers)
        self.assertIn("Score (%)", headers)
        self.assertIn("Quiz passed", headers)
        self.assertIn("Comments - Primary Channel", headers)
        self.assertIn("Service Rating [Speed]", headers)
        self.assertIn("Service Rating [Clarity]", headers)
        self.assertEqual(payload["user_input_ids"], [self.submission.id])
        row = payload["values"][1]
        self.assertEqual(row[headers.index("Participant")], "Mina Patel")
        self.assertEqual(row[headers.index("Primary Channel")], "Portal")
        self.assertEqual(row[headers.index("Comments - Primary Channel")], "Smooth setup")
        self.assertEqual(row[headers.index("Service Rating [Speed]")], "High")
        self.assertEqual(row[headers.index("Headline Note")], "Ready for Q1")
        self.assertIsInstance(row[headers.index("Target Launch")], int)
        self.assertIsInstance(row[headers.index("Score (%)")], float)
        self.assertIsInstance(row[headers.index("Quiz passed")], bool)

        # Verify statistics page embeds Open in Spreadsheet POST form and redirects cleanly
        import re

        self.authenticate("admin", "admin")
        stats = self.url_open(f"/survey/results/{self.survey.id}")
        self.assertEqual(stats.status_code, 200)
        self.assertIn(f"/survey/{self.survey.id}/analyze-results", stats.text)
        m_csrf = re.search(
            r'name=["\']csrf_token["\'][^>]*value=["\']([^"\']+)["\']'
            r'|value=["\']([^"\']+)["\'][^>]*name=["\']csrf_token["\']',
            stats.text,
        )
        csrf_val = (m_csrf.group(1) or m_csrf.group(2)) if m_csrf else self.csrf_token()
        resp = self.url_open(
            f"/survey/{self.survey.id}/analyze-results",
            data={"csrf_token": csrf_val},
            allow_redirects=False,
        )
        self.assertIn(resp.status_code, (302, 303))
        self.assertIn(
            f"/odoo/surveys/{self.survey.id}/spreadsheet/{linked.id}",
            resp.headers.get("Location", ""),
        )
        # Verify nested survey spreadsheet redirect path mounts the editor in the browser
        nested_path = f"/odoo/surveys/{self.survey.id}/spreadsheet/{linked.id}"
        script = """
        (async () => {
            const deadline = Date.now() + 25000;
            while (Date.now() < deadline) {
                const canvas = document.querySelector(".o-spreadsheet .o-grid canvas");
                if (canvas && window.location.pathname.includes("/spreadsheet/")) {
                    console.log("test successful");
                    return;
                }
                await new Promise((r) => setTimeout(r, 200));
            }
            console.error("SURVEY_ROUTE_TIMEOUT:", window.location.href);
        })();
        """
        self.browser_js(
            nested_path,
            script,
            login="admin",
            ready="document.readyState === 'complete'",
        )
