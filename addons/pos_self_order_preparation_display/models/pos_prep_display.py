# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosPrepDisplay(models.Model):  # pos-sopd
    _inherit = 'pos.prep.display'  # pdis-bridge

    def _paper_status_change(self, pos_config):  # pdis-bridge
        if isinstance(pos_config, models.BaseModel):  # pdis-bridge
            configs = pos_config
        else:
            configs = self.env['pos.config'].browse(pos_config)  # pdis-bridge
        displays = self or self.search([])  # pdis-bridge
        for config in configs:
            for display in displays:
                matched = display._get_pos_config_ids()  # pdis-bridge
                if matched and config not in matched:  # pdis-bridge
                    continue
                display._send_bus_message('PAPER_STATUS', {  # pdis-bridge
                    'id': config.id,
                    'name': config.name,
                    'has_paper': config.has_paper,  # pdis-bridge
                })
        return True

    @api.model
    def change_paper_status(self, config_id, has_paper):  # pdis-bridge
        config = self.env['pos.config'].browse(int(config_id)).exists()  # pdis-bridge
        if not config:
            return False
        if bool(config.has_paper) != bool(has_paper):  # pdis-bridge
            config.write({'has_paper': bool(has_paper)})  # pdis-bridge
        self.search([])._paper_status_change(config)  # pdis-bridge
        return True
