# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPrepDisplay(models.Model):  # pos-sopd
    _inherit = 'pos.prep.display'

    def _paper_status_change(self, pos_config):
        if isinstance(pos_config, models.BaseModel):
            configs = pos_config
        else:
            configs = self.env['pos.config'].browse(pos_config)
        displays = self or self.search([])
        for config in configs:
            for display in displays:
                matched = display._get_pos_config_ids()
                if matched and config not in matched:
                    continue
                display._send_bus_message('PAPER_STATUS', {
                    'id': config.id,
                    'name': config.name,
                    'has_paper': config.has_paper,
                })
        return True

    @api.model
    def change_paper_status(self, config_id, has_paper):
        config = self.env['pos.config'].browse(int(config_id)).exists()
        if not config:
            return False
        if bool(config.has_paper) != bool(has_paper):
            config.write({'has_paper': bool(has_paper)})
        self.search([])._paper_status_change(config)
        return True
