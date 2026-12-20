# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only


def uninstall_hook(env):
    """Detach the core kWh unit from the ESG joule reference before J is removed."""
    kwh = env.ref("uom.product_uom_kwh", raise_if_not_found=False)
    if kwh:
        kwh.write({"relative_factor": 1.0, "relative_uom_id": False})
