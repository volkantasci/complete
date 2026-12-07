# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.payment import reset_payment_provider, setup_provider

from . import controllers, models


def post_init_hook(env):
    setup_provider(env, "custom", custom_mode="sepa_direct_debit")
    sepa_zone = env.ref("base.sepa_zone", raise_if_not_found=False)
    eur = env.ref("base.EUR", raise_if_not_found=False)
    providers = (
        env["payment.provider"]
        .sudo()
        .search([("code", "=", "custom"), ("custom_mode", "=", "sepa_direct_debit")])
    )
    for prov in providers:
        vals = {}
        if eur and not prov.available_currency_ids:
            vals["available_currency_ids"] = [(6, 0, [eur.id])]
        if sepa_zone and not prov.available_country_ids:
            vals["available_country_ids"] = [(6, 0, sepa_zone.country_ids.ids)]
        if vals:
            prov.write(vals)


def uninstall_hook(env):
    reset_payment_provider(env, "custom", custom_mode="sepa_direct_debit")
