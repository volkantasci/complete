# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ResGroupsEsg(models.Model):
    _inherit = "res.groups"

    @api.model
    def _get_light_group_xmlids(self):
        xmlids = list(super()._get_light_group_xmlids())
        if self.env.registry.ready:
            xmlids.append("esg.esg_group_user")
        return xmlids
