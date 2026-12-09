# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import hooks, models


def _update_default_rules(env):
    hooks._install_default_records(env)
    env["data_merge.model"]._update_default_rules()
