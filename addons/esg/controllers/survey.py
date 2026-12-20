# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.survey.controllers.main import Survey
from odoo.http import request


class EsgMetricSurvey(Survey,):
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
            and not request.env.user._is_public()
            and request.env.user.has_group("esg.esg_group_manager")
        ):
            return super()._check_validity(
                survey_sudo,
                answer_sudo,
                answer_token,
                ensure_token=ensure_token,
                check_partner=False,
            )
        return code
