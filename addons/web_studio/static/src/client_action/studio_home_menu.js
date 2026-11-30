// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy } from "@odoo/owl";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";
import { tileIcon } from "@web_enterprise/home_menu/home_menu";

import { EditAppIconDialog } from "@web_studio/app_creator/icon_designer";

export class StudioHomeMenu extends Component {
    static template = "web_studio.StudioHomeMenu";

    setup() {
        this.studio = useService("studio");
        this.menu = useService("menu");
        this.dialog = useService("dialog");
        this.state = proxy({ rev: 0 });
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => {
            this.state.rev += 1;
        });
    }

    get appTiles() {
        void this.state.rev;
        return this.menu.getApps().map((app) => ({
            ...app,
            icon: tileIcon(app),
        }));
    }

    get hasCustomBg() {
        const root = this.menu.getMenu("root");
        return Boolean(root && root.backgroundImage);
    }

    get customBgStyle() {
        const cid = user.activeCompany && user.activeCompany.id;
        if (!this.hasCustomBg || !cid) {
            return "";
        }
        return `background-image: url('/web/image/res.company/${cid}/background_image');`;
    }

    async onNewApp() {
        await this.studio.openAppCreator();
    }

    async onOpenApp(tile) {
        await this.studio.openMenuAction(tile);
    }

    onEditAppIcon(tile) {
        this.dialog.add(EditAppIconDialog, {
            menuId: tile.id,
            appName: tile.name,
            initialIcon: tile.icon,
            onSaved: async () => {
                await this.menu.reload();
                this.state.rev += 1;
            },
        });
    }
}
