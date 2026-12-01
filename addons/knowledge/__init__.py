# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from . import controllers, models, wizard
from .hooks import (
    _init_private_article_per_user,
    _uninstall_knowledge,
    pre_init_knowledge,
)
