# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _update_default_rules(env):
    env["data_merge.model"]._update_default_rules()
