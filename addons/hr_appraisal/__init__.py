# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo.api import Environment

from . import models, wizard


def _seed_appraisal_scales(env: Environment) -> None:
    """Populate initial evaluation scale entries for existing companies."""
    companies = env["res.company"].sudo().search([])
    env["hr.appraisal.note"].sudo()._ensure_company_defaults(companies)
    default_tpl = env.ref(
        "hr_appraisal.mail_template_appraisal_confirmation", raise_if_not_found=False
    )
    if default_tpl:
        missing = companies.filtered(lambda c: not c.appraisal_confirm_mail_template)
        if missing:
            missing.write({"appraisal_confirm_mail_template": default_tpl.id})
