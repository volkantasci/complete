# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from . import models


def tr_cheques_post_init(env):
    """The default portfolio accounts and journal for the companies on the Turkish chart."""
    env['res.company'].search([('chart_template', '=', 'tr')])._tr_chq_setup()
