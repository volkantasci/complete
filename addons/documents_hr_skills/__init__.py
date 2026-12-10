# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _post_init_hook(env) -> None:
    """Create the reserved Certificate subfolder inside every existing employee folder."""
    employees = env["hr.employee"].sudo().with_context(active_test=False).search([])
    employees._generate_employee_certificate_folder()
