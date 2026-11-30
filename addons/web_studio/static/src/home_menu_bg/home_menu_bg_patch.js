// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onMounted, onWillUnmount } from "@odoo/owl";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { CwsHomeMenu } from "@web_enterprise/home_menu/home_menu";

patch(CwsHomeMenu.prototype, {
    setup() {
        super.setup(...arguments);
        this.menuSvc = useService("menu");
        onMounted(() => {
            this._syncCompanyWallpaper();
        });
        onWillUnmount(() => {
            this._clearCompanyWallpaper();
        });
    },

    _syncCompanyWallpaper() {
        const rootMenu = this.menuSvc.getMenu("root");
        const hasBg = Boolean(rootMenu && rootMenu.backgroundImage);
        const companyId = user.activeCompany && user.activeCompany.id;
        if (hasBg && companyId) {
            const url = `/web/image/res.company/${companyId}/background_image`;
            document.body.classList.add("o_home_menu_background_custom");
            document.body.style.setProperty("--studio-home-bg-image", `url('${url}')`);
        } else {
            this._clearCompanyWallpaper();
        }
    },

    _clearCompanyWallpaper() {
        document.body.classList.remove("o_home_menu_background_custom");
        document.body.style.removeProperty("--studio-home-bg-image");
    },
});
