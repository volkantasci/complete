/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { BurgerMenuDialog } from "@point_of_sale/app/components/navbar/burger_menu/burger_menu_dialog";
import { cookie } from "@web/core/browser/cookie";

patch(BurgerMenuDialog.prototype, {
    get isDarkMode() {
        return (cookie.get("pos_color_scheme") || "light") === "dark";
    },
    get themeToggleLabel() {
        return this.isDarkMode ? "Switch to Light Mode" : "Switch to Dark Mode";
    },
    get themeToggleIcon() {
        return this.isDarkMode ? "light_mode" : "dark_mode";
    },
    async toggleColorScheme() {
        const next = this.isDarkMode ? "light" : "dark";
        cookie.set("pos_color_scheme", next, { path: "/", sameSite: "Lax" });
        window.location.reload();
    },
    toggleDarkMode() {
        return this.toggleColorScheme();
    },
});
