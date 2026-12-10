# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import date, datetime

from odoo import _, api, models
from odoo import fields as of
from odoo.addons.spreadsheet.utils.helpers import DEFAULT_SHEET_ID, spreadsheet_safe_batch
from odoo.exceptions import AccessError, MissingError, UserError

_SURVEY_MODEL = "survey.survey"
_DOC_MODEL = "documents.document"
_ACCESS_MODEL = "documents.access"
_FOLDER_PARAM = "documents_spreadsheet_survey.survey_folder"
_OSHEET_MIME = "application/o-spreadsheet"
_SERIAL_ORIGIN_DATE = date(1899, 12, 30)
_SERIAL_ORIGIN_DT = datetime(1899, 12, 30, 0, 0, 0)
_DATE_FMT = "yyyy-mm-dd"
_DATETIME_FMT = "yyyy-mm-dd hh:mm:ss"


def _date_to_serial(value: date) -> int:
    return (value - _SERIAL_ORIGIN_DATE).days


def _datetime_to_serial(record, value: datetime) -> float:
    localized = of.Datetime.context_timestamp(record, value)
    naive = localized.replace(tzinfo=None)
    return round((naive - _SERIAL_ORIGIN_DT).total_seconds() / 86400.0, 8)


def _participant_caption(submission) -> str:
    if submission.partner_id and submission.partner_id.name:
        return submission.partner_id.name
    if submission.email:
        return submission.email
    if submission.nickname:
        return submission.nickname
    return _("Anonymous")


class SurveySpreadsheetLink(models.Model):
    _inherit = _SURVEY_MODEL

    spreadsheet_document_id = of.Many2one(
        _DOC_MODEL,
        string="Results Spreadsheet",
        copy=False,
        ondelete="set null",
    )

    @api.model
    def _get_survey_folder_sudo(self):
        params = self.env["ir.config_parameter"].sudo()
        doc_sudo = self.env[_DOC_MODEL].sudo().with_context(active_test=False)
        stored = params.get_str(_FOLDER_PARAM, "")
        if stored and stored.isdigit():
            folder = doc_sudo.browse(int(stored)).exists()
            if folder and folder.type == "folder":
                if not folder.active:
                    folder.write({"active": True, "trashed_date": False})
                return folder
        created = doc_sudo.with_context(documents_skip_audit=True).create(
            {
                "name": _("Survey"),
                "type": "folder",
                "folder_id": False,
                "access_internal": "none",
                "access_via_link": "none",
                "owner_id": False,
            }
        )
        params.set_str(_FOLDER_PARAM, str(created.id))
        return created

    def _build_question_descriptors(self) -> list[dict]:
        descriptors: list[dict] = []
        questions = self.question_ids.sorted(key=lambda q: (q.sequence, q.id))
        for q in questions:
            qtype = q.question_type
            if qtype in ("simple_choice", "multiple_choice"):
                descriptors.append({"kind": "choice", "question": q, "header": q.title or ""})
                if q.comments_allowed and not q.comment_count_as_answer:
                    descriptors.append(
                        {
                            "kind": "comment",
                            "question": q,
                            "header": _("Comments - %s", q.title or ""),
                        }
                    )
            elif qtype == "matrix":
                for row in q.matrix_row_ids.sorted(key=lambda r: (r.sequence, r.id)):
                    descriptors.append(
                        {
                            "kind": "matrix_row",
                            "question": q,
                            "row": row,
                            "header": f"{q.title or ''} [{row.value or ''}]",
                        }
                    )
                if q.comments_allowed:
                    descriptors.append(
                        {
                            "kind": "comment",
                            "question": q,
                            "header": _("Comments - %s", q.title or ""),
                        }
                    )
            else:
                descriptors.append({"kind": "scalar", "question": q, "header": q.title or ""})
        return descriptors

    def _extract_answer_cell(self, descriptor: dict, lines) -> tuple[object, str]:
        kind = descriptor["kind"]
        q = descriptor["question"]
        q_lines = [ln for ln in lines if ln.question_id.id == q.id and not ln.skipped]
        if not q_lines:
            return "", ""
        if kind == "choice":
            parts = []
            for ln in q_lines:
                if ln.answer_type == "suggestion" and ln.suggested_answer_id:
                    parts.append(
                        ln.suggested_answer_id.value_label or ln.suggested_answer_id.value or ""
                    )
                elif (
                    ln.answer_type == "char_box" and q.comment_count_as_answer and ln.value_char_box
                ):
                    parts.append(ln.value_char_box)
            return ", ".join(p for p in parts if p), ""
        if kind == "comment":
            comments = [
                ln.value_char_box
                for ln in q_lines
                if ln.answer_type == "char_box" and ln.value_char_box
            ]
            return ", ".join(comments), ""
        if kind == "matrix_row":
            row_id = descriptor["row"].id
            picked = [
                ln.suggested_answer_id.value_label or ln.suggested_answer_id.value or ""
                for ln in q_lines
                if ln.matrix_row_id.id == row_id and ln.suggested_answer_id
            ]
            return ", ".join(p for p in picked if p), ""
        ln = q_lines[0]
        atype = ln.answer_type
        if atype == "date" and ln.value_date:
            return _date_to_serial(ln.value_date), _DATE_FMT
        if atype == "datetime" and ln.value_datetime:
            return _datetime_to_serial(self, ln.value_datetime), _DATETIME_FMT
        if atype == "numerical_box":
            return float(ln.value_numerical_box or 0.0), ""
        if atype == "scale":
            return int(ln.value_scale or 0), ""
        if atype == "char_box":
            return ln.value_char_box or "", ""
        if atype == "text_box":
            return ln.value_text_box or "", ""
        return "", ""

    def _get_survey_values(self) -> dict:
        self.ensure_one()
        show_attempts = bool(self.is_attempts_limited)
        show_score = self.scoring_type != "no_scoring"
        show_passed = bool(show_score and (self.scoring_success_min or 0) > 0)
        q_descriptors = self._build_question_descriptors()

        headers = [_("Timestamp"), _("Participant"), _("Status")]
        if show_attempts:
            headers.append(_("Attempts"))
        if show_score:
            headers.append(_("Score (%)"))
        if show_passed:
            headers.append(_("Quiz passed"))
        headers.extend(desc["header"] for desc in q_descriptors)

        state_field = self.env["survey.user_input"]._fields["state"]
        state_labels = dict(state_field._description_selection(self.env))

        submissions = self.env["survey.user_input"].search(
            [
                ("survey_id", "=", self.id),
                ("test_entry", "=", False),
                ("state", "=", "done"),
            ],
            order="end_datetime desc, id desc",
        )
        rows = [headers]
        formats = [["" for _ in headers]]
        input_ids: list[int] = []
        attempts_fmt = f'0"/{self.attempts_limit}"'

        for sub in submissions:
            stamp = sub.end_datetime or sub.start_datetime or sub.create_date
            row_vals: list[object] = [
                _datetime_to_serial(self, stamp) if stamp else "",
                _participant_caption(sub),
                state_labels.get(sub.state, sub.state or ""),
            ]
            row_fmts: list[str] = [_DATETIME_FMT if stamp else "", "", ""]
            if show_attempts:
                row_vals.append(int(sub.attempts_number or 1))
                row_fmts.append(attempts_fmt)
            if show_score:
                row_vals.append(round(float(sub.scoring_percentage or 0.0) / 100.0, 6))
                row_fmts.append("0.00%")
            if show_passed:
                row_vals.append(bool(sub.scoring_success))
                row_fmts.append("")
            lines = sub.user_input_line_ids
            for desc in q_descriptors:
                cval, cfmt = self._extract_answer_cell(desc, lines)
                row_vals.append(cval)
                row_fmts.append(cfmt)
            rows.append(row_vals)
            formats.append(row_fmts)
            input_ids.append(sub.id)

        return {
            "values": rows,
            "formats": formats,
            "user_input_ids": input_ids,
        }

    @api.readonly
    @api.model
    @spreadsheet_safe_batch
    def get_survey_results_for_spreadsheet(self, survey_ids: list) -> list[dict]:
        output: list[dict] = []
        for raw_id in survey_ids or []:
            try:
                sid = int(raw_id)
            except (TypeError, ValueError) as exc:
                raise UserError(_("Invalid survey identifier.")) from exc
            if sid <= 0:
                raise UserError(_("The requested survey could not be found."))
            survey = self.browse(sid)
            try:
                if not survey.exists():
                    raise UserError(_("Survey #%s is unavailable.", sid))
                survey.check_access("read")
                output.append(survey._get_survey_values())
            except (AccessError, MissingError) as exc:
                raise UserError(_("You cannot access survey #%s.", sid)) from exc
        return output

    def _build_linked_survey_workbook(self) -> dict:
        self.ensure_one()
        workbook = self.env["spreadsheet.mixin"]._empty_spreadsheet_data()
        sheet = workbook["sheets"][0]
        sheet.setdefault("id", DEFAULT_SHEET_ID)
        sheet["name"] = _("Results")
        sheet["cells"] = {"A1": f"=ODOO.SURVEY({self.id})"}
        sheet["panes"] = {"xSplit": 0, "ySplit": 1}
        sheet["cols"] = {str(idx): {"size": 210} for idx in range(10)}
        sheet["tables"] = [
            {
                "range": "A1",
                "type": "dynamic",
                "config": {
                    "hasFilters": True,
                    "totalRow": False,
                    "firstColumn": False,
                    "lastColumn": False,
                    "numberOfHeaders": 1,
                    "bandedRows": True,
                    "bandedColumns": False,
                    "styleId": "TableStyleMedium5",
                },
            }
        ]
        return workbook

    def _ensure_partner_edit_grant_sudo(self, document, partner) -> None:
        if not partner:
            return
        access_sudo = self.env[_ACCESS_MODEL].sudo()
        existing = access_sudo.search(
            [("document_id", "=", document.id), ("partner_id", "=", partner.id)],
            limit=1,
        )
        if existing:
            if existing.role != "edit":
                existing.write({"role": "edit"})
        else:
            access_sudo.create(
                {
                    "document_id": document.id,
                    "partner_id": partner.id,
                    "role": "edit",
                }
            )

    def action_survey_open_linked_spreadsheet(self) -> dict:
        self.ensure_one()
        self.check_access("write")
        folder = self._get_survey_folder_sudo()
        doc = self.sudo().with_context(active_test=False).spreadsheet_document_id
        if not doc or not doc.exists():
            doc = (
                self.env[_DOC_MODEL]
                .sudo()
                .with_context(documents_skip_audit=True, skip_sheet_contrib=True)
                .create(
                    {
                        "name": f"{self.title} (#{self.id})",
                        "type": "binary",
                        "handler": "spreadsheet",
                        "mimetype": _OSHEET_MIME,
                        "folder_id": folder.id,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "owner_id": False,
                        "spreadsheet_data": json.dumps(self._build_linked_survey_workbook()),
                    }
                )
            )
            self.sudo().write({"spreadsheet_document_id": doc.id})
        elif not doc.active:
            doc.sudo().action_unarchive()
        self._ensure_partner_edit_grant_sudo(doc, self.env.user.partner_id)
        return doc.with_user(self.env.user).action_open_spreadsheet()
