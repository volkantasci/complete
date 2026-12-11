# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.survey.controllers.main import Survey
from odoo.fields import Domain
from odoo.http import request


def _viewer_contacts(user) -> set[int]:
    ids = set()
    if user.partner_id:
        ids.add(user.partner_id.id)
    for emp in user.sudo().employee_ids:
        if emp.work_contact_id:
            ids.add(emp.work_contact_id.id)
    return ids


def _is_self_appraisee(user, appraisal) -> bool:
    if not appraisal or user._is_superuser():
        return False
    emp_uid = appraisal.sudo().employee_id.user_id.id
    return bool(emp_uid and emp_uid == user.id)


def _is_authorized_reviewer(user, appraisal) -> bool:
    if not appraisal or _is_self_appraisee(user, appraisal):
        return False
    if user._is_superuser() or user.has_group("hr_appraisal.group_hr_appraisal_user"):
        return True
    mgr_uids = set(appraisal.sudo().manager_ids.mapped("user_id").ids)
    return user.id in mgr_uids


def _render_forbidden_survey(survey=None):
    return request.render(
        "survey.survey_403_page",
        {"survey": survey or request.env["survey.survey"]},
        status=403,
    )


class AppraisalSurveyController(Survey):
    def _check_validity(
        self, survey_sudo, answer_sudo, answer_token, ensure_token=True, check_partner=True
    ):
        code = super()._check_validity(
            survey_sudo,
            answer_sudo,
            answer_token,
            ensure_token=ensure_token,
            check_partner=check_partner,
        )
        if (
            code == "answer_wrong_user"
            and answer_sudo
            and answer_sudo.appraisal_id
            and answer_sudo.partner_id
            and not request.env.user._is_public()
            and answer_sudo.partner_id.id in _viewer_contacts(request.env.user)
        ):
            return super()._check_validity(
                survey_sudo,
                answer_sudo,
                answer_token,
                ensure_token=ensure_token,
                check_partner=False,
            )
        return code

    def _get_access_data(self, survey_token, answer_token, ensure_token=True, check_partner=True):
        data = super()._get_access_data(
            survey_token,
            answer_token,
            ensure_token=ensure_token,
            check_partner=check_partner,
        )
        answer_sudo = data.get("answer_sudo")
        if answer_sudo and answer_sudo.appraisal_id:
            user = request.env.user
            linked_appraisal = answer_sudo.appraisal_id
            if (
                _is_authorized_reviewer(user, linked_appraisal)
                and data.get("validity_code") == "answer_deadline"
            ):
                data["has_survey_access"] = True
                data["can_answer"] = False
                path = getattr(request, "httprequest", None) and request.httprequest.path or ""
                if "/print/" in path:
                    data["validity_code"] = True
        return data

    def _get_results_page_user_input_domain(self, survey, **post):
        domain = super()._get_results_page_user_input_domain(survey, **post)
        raw_aid = post.get("appraisal_id") or request.env.context.get("appraisal_results_id")
        if raw_aid:
            try:
                aid = int(raw_aid)
            except (TypeError, ValueError):
                return Domain.FALSE
            appraisal = request.env["hr.appraisal"].sudo().browse(aid).exists()
            user = request.env.user
            if not appraisal or _is_self_appraisee(user, appraisal):
                return Domain.FALSE
            extra = [Domain("appraisal_id", "=", appraisal.id), Domain("state", "=", "done")]
            if not _is_authorized_reviewer(user, appraisal):
                extra.append(Domain("partner_id", "in", sorted(_viewer_contacts(user))))
            return Domain.AND([domain, *extra])
        if survey.sudo().survey_type == "appraisal" and not request.env.su:
            return Domain.AND(
                [domain, Domain("appraisal_id.employee_id.user_id", "!=", request.env.uid)]
            )
        return domain

    @http.route(
        '/survey/results/<model("survey.survey"):survey>',
        type="http",
        auth="user",
        website=True,
    )
    def survey_report(self, survey, answer_token=None, **post):
        raw_aid = post.get("appraisal_id")
        if raw_aid:
            try:
                aid = int(raw_aid)
            except (TypeError, ValueError):
                return request.not_found()
            appraisal = request.env["hr.appraisal"].sudo().browse(aid).exists()
            if not appraisal:
                return request.not_found()
            if _is_self_appraisee(request.env.user, appraisal):
                return _render_forbidden_survey(survey.sudo())
            post = dict(post, finished="true", appraisal_id=str(aid))
        return super().survey_report(survey, answer_token=answer_token, **post)

    @http.route(
        "/appraisal/<int:appraisal_id>/results",
        type="http",
        auth="user",
        website=True,
    )
    def appraisal_survey_results(self, appraisal_id, survey_id=None, **post):
        appraisal = request.env["hr.appraisal"].sudo().browse(appraisal_id).exists()
        if not appraisal:
            return request.not_found()
        user = request.env.user
        if _is_self_appraisee(user, appraisal):
            return _render_forbidden_survey(appraisal.survey_ids[:1])

        contacts = _viewer_contacts(user)
        all_inputs = appraisal.employee_feedback_ids.filtered(lambda r: not r.test_entry)
        is_reviewer = _is_authorized_reviewer(user, appraisal)
        if not is_reviewer and not all_inputs.filtered(lambda r: r.partner_id.id in contacts):
            return _render_forbidden_survey(appraisal.survey_ids[:1])

        survey = request.env["survey.survey"].sudo()
        if survey_id:
            try:
                survey = survey.browse(int(survey_id)).exists()
            except (TypeError, ValueError):
                survey = survey.browse()
        if not survey:
            survey = all_inputs.mapped("survey_id")[:1] or appraisal.survey_ids[:1]
        if not survey:
            return request.not_found()

        scoped_inputs = all_inputs.filtered(
            lambda r, sid=survey.id: r.survey_id.id == sid and r.state == "done"
        )
        if not is_reviewer:
            scoped_inputs = scoped_inputs.filtered(lambda r: r.partner_id.id in contacts)

        filter_post = dict(post, appraisal_id=str(appraisal.id), finished="true")
        user_input_lines, search_filters = self._extract_filters_data(survey, filter_post)
        survey_data = survey._prepare_statistics(user_input_lines)
        question_and_page_data = survey.question_and_page_ids._prepare_statistics(user_input_lines)
        requestor_names = list(
            dict.fromkeys(inp.requested_by.display_name for inp in all_inputs if inp.requested_by)
        )
        values = {
            "survey": survey,
            "question_and_page_data": question_and_page_data,
            "survey_data": survey_data,
            "search_filters": search_filters,
            "search_finished": True,
            "search_failed": False,
            "search_passed": False,
            "appraisal": appraisal,
            "appraisal_answers": scoped_inputs,
            "appraisal_requestors": ", ".join(requestor_names) or appraisal.create_uid.display_name,
            "appraisal_back_url": f"/odoo/action-hr_appraisal.action_hr_appraisal/{appraisal.id}",
        }
        return request.render("survey.survey_page_statistics", values)
