// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { CompleteShopFloorAction } from "@mrp_workorder/js/shop_floor_action";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

const shopFloorMaintenancePatch = {
    getWoWarningOptionTiles(wo) {
        const tiles = [...super.getWoWarningOptionTiles(wo)];
        tiles.push({
            key: "request_maintenance",
            order: 20,
            icon: "build",
            label: _t("Request Maintenance"),
            onClick: () => this.onOptRequestMaintenance(wo),
        });
        tiles.sort((a, b) => (a.order || 50) - (b.order || 50));
        return tiles;
    },

    async onOptRequestMaintenance(wo) {
        if (!wo || !wo.id) {
            return;
        }
        this.closeModal();
        try {
            const act = await this.orm.call("mrp.workorder", "button_maintenance_req", [[wo.id]]);
            if (act) {
                await this.action.doAction(act, { onClose: () => this.refreshState() });
            }
        } catch (err) {
            this._notifyError(err);
        }
    },
};

patch(CompleteShopFloorAction.prototype, shopFloorMaintenancePatch);
