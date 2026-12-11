# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report


def _populate_skills_for_confirmed(env) -> None:
    """Snapshot active employee skills for appraisals already in Ongoing state."""
    ongoing = env["hr.appraisal"].sudo().search([("state", "=", "2_pending")])
    without_skills = ongoing.filtered(lambda rec: not rec.appraisal_skill_ids)
    if without_skills:
        without_skills._copy_skills_when_confirmed()
