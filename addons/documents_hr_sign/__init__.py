# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models
from .models.hr_sign_archival import pin_direct_sign_action_on_companies


def _embed_sign_post_init(env) -> None:
    """Pin the direct Sign server action into every active company's Employees folder."""
    companies = env["res.company"].sudo().search([("active", "=", True)])
    pin_direct_sign_action_on_companies(env, companies)
