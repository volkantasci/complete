# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from . import controllers, models


def _provision_website_push_accounts(env):
    env["website"].sudo().search([])._create_push_accounts()


def post_init_hook(env):
    _provision_website_push_accounts(env)
