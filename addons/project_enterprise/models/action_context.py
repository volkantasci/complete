# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tools.safe_eval import safe_eval


def action_context_values(action, record_id=None, uid=None):
    """Return the context carried by a raw action dict, always as a dictionary.

    ``ir.actions.act_window`` keeps its context as a Python literal, so
    ``read()`` hands the string back unevaluated. Unpacking such a string
    with ``**`` or feeding it to ``dict()`` would blow up (or iterate over
    its characters), so the literal is evaluated first — with the acting
    record's id and the current uid exposed to it — and anything that is
    not a mapping degrades to an empty context.
    """
    raw = (action or {}).get('context')
    if isinstance(raw, dict):
        return dict(raw)
    if not isinstance(raw, str) or not raw.strip():
        return {}
    namespace = {
        'uid': uid,
        'active_id': record_id,
        'active_ids': [record_id] if record_id else [],
    }
    try:
        evaluated = safe_eval(raw, namespace)
    except Exception:
        return {}
    return dict(evaluated) if isinstance(evaluated, dict) else {}