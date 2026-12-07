# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Install and uninstall lifecycle hooks for the SEPA Direct Debit payment provider."""

from odoo.addons.payment import reset_payment_provider, setup_provider

from . import controllers, models

_MODE = "sepa_direct_debit"


def post_init_hook(env):
    setup_provider(env, "custom", custom_mode=_MODE)
    zone = env.ref("base.sepa_zone", raise_if_not_found=False)
    euro = env.ref("base.EUR", raise_if_not_found=False)
    sdd_providers = (
        env["payment.provider"]
        .sudo()
        .search([("custom_mode", "=", _MODE), ("code", "=", "custom")])
    )
    for rec in sdd_providers:
        patch = {}
        if euro and not rec.available_currency_ids:
            patch["available_currency_ids"] = [(6, 0, [euro.id])]
        if zone and not rec.available_country_ids:
            patch["available_country_ids"] = [(6, 0, zone.country_ids.ids)]
        if patch:
            rec.write(patch)


def uninstall_hook(env):
    reset_payment_provider(env, "custom", custom_mode=_MODE)
