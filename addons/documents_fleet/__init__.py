# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models


def _documents_fleet_post_init(env) -> None:
    """Assign the seeded Fleet workspace folder to companies without one and pin its action."""
    fleet_folder = env.ref("documents_fleet.document_fleet_folder", raise_if_not_found=False)
    if not fleet_folder:
        return
    companies = env["res.company"].sudo().search([("documents_fleet_folder", "=", False)])
    if companies:
        companies.write({"documents_fleet_folder": fleet_folder.id})
    env["documents.document"].sudo()._data_embed_if_records_exist(
        ["documents_fleet.document_fleet_folder"],
        ["documents_fleet.ir_actions_server_link_to_vehicle"],
    )
