# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# studio_mixin must load before models inheriting it.
from . import studio_mixin  # noqa: I001
from . import (
    base,
    ir_model_studio,
    ir_tracking,
    ir_ui_view_studio,
    studio_approval,
    studio_export,
)
