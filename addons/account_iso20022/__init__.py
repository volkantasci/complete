# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from . import models


def init_initiating_party_names(env) -> None:
    """Post-init hook.

    Backfills ``iso20022_initiating_party_name`` on all companies using
    the EPC Latin character sanitization when the field is empty.
    """
    from .models.iso20022_text import epc_sanitize_text

    companies = env["res.company"].search(
        [("iso20022_initiating_party_name", "=", False)]
    )
    for company in companies:
        name = company.partner_id.name
        if not name:
            continue
        company.iso20022_initiating_party_name = epc_sanitize_text(name, 70)