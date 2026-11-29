# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from . import models


def tr_closing_post_init(env):
    """The default reflection rules for the companies on the Turkish chart."""
    companies = env['res.company'].search([('chart_template', '=', 'tr')])
    env['complete.tr.reflection.rule']._tr_fill_defaults(companies)
