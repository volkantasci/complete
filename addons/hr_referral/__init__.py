# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import controllers, models, wizard


def uninstall_hook(env):
    for xmlid in (
        "hr_recruitment.crm_case_categ0_act_job",
        "hr_recruitment.action_hr_job_applications",
    ):
        action = env.ref(xmlid, raise_if_not_found=False)
        if not action:
            continue
        if action.domain and "is_accessible_to_current_user" in action.domain:
            action.write({"domain": False})
