# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ResGroups(models.Model):
    _inherit = "res.groups"

    def _get_light_group_xmlids(self):
        xmlids = list(super()._get_light_group_xmlids())
        for xid in (
            "mrp_workorder.group_mrp_wo_shop_floor",
            "mrp_workorder.group_mrp_wo_tablet_timer",
        ):
            if xid not in xmlids:
                xmlids.append(xid)
        return xmlids
