# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from ast import literal_eval

from . import controllers, models, wizard


def uninstall_hook(env) -> None:
    """Restore the standalone Email Marketing mailings action domain on uninstall."""
    action = env.ref("mass_mailing.mailing_mailing_action_mail", raise_if_not_found=False)
    if not action or not action.domain:
        return
    try:
        parsed = literal_eval(action.domain)
    except (SyntaxError, ValueError):
        return
    if not isinstance(parsed, list):
        return
    cleaned = [
        clause
        for clause in parsed
        if not (
            isinstance(clause, (list, tuple))
            and clause
            and clause[0] == "use_in_marketing_automation"
        )
    ]
    if len(cleaned) != len(parsed):
        action.sudo().write({"domain": repr(cleaned)})
