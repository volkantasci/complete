// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, signal, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { tileIcon } from "@web_enterprise/home_menu/home_menu";

import { EditMenuDialog } from "@web_studio/dialogs/edit_menu_dialog";
import { NewModelDialog } from "@web_studio/dialogs/new_model_dialog";

export class StudioNavbar extends Component {
    static template = "web_studio.StudioNavbar";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        mode: t.string(),
    });

    bgInputRef = signal.ref();

    setup() {
        this.studio = useService("studio");
        this.menu = useService("menu");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
    }

    get activeApp() {
        return this.menu.getCurrentApp() || this.menu.getApps()[0] || null;
    }

    get activeAppIcon() {
        return this.activeApp ? tileIcon(this.activeApp) : { kind: "default", src: "" };
    }

    get appSectionMenus() {
        if (!this.activeApp) {
            return [];
        }
        const tree = this.menu.getMenuAsTree(this.activeApp.id);
        return (tree && tree.childrenTree) || [];
    }

    get hasCustomBackground() {
        const root = this.menu.getMenu("root");
        return Boolean(root && root.backgroundImage);
    }

    async onBackToHome() {
        await this.studio.openHomeMenu();
    }

    async onSelectMenu(menuItem) {
        await this.studio.openMenuAction(menuItem);
    }

    onTriggerChangeBg() {
        const input = this.bgInputRef();
        if (input) {
            input.click();
        }
    }

    async onBgFileChosen(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) {
            return;
        }
        const dataUrl = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = reject;
            reader.readAsDataURL(file);
        });
        await rpc("/web_studio/set_background_image", { image_data: dataUrl });
        await this.menu.reload();
        this.notification.add(_t("Home Menu background updated."), { type: "success" });
    }

    onResetBackground() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Reset Default Background"),
            body: _t("Remove the custom company Home Menu wallpaper and restore the default backdrop?"),
            confirmLabel: _t("Reset"),
            confirm: async () => {
                await rpc("/web_studio/reset_background_image", {});
                await this.menu.reload();
                this.notification.add(_t("Default background restored."), { type: "success" });
            },
            cancel: () => {},
        });
    }

    async onOpenExport() {
        await this.action.doAction("web_studio.action_studio_export_wizard");
    }

    async onOpenImport() {
        await this.action.doAction("base_import_module.action_view_base_module_import", {
            onClose: async () => {
                await this.menu.reload();
            },
        });
    }

    onOpenEditMenu() {
        if (!this.activeApp) {
            return;
        }
        this.dialog.add(EditMenuDialog, {
            rootMenuId: this.activeApp.id,
            onSaved: async () => {
                await this.menu.reload();
            },
        });
    }

    onOpenNewModel() {
        this.dialog.add(NewModelDialog, {
            parentMenuId: this.activeApp ? this.activeApp.id : false,
            onCreated: async (res) => {
                await this.menu.reload();
                if (res && res.action_id) {
                    await this.studio.open("editor", res.action_id, { viewType: "form" });
                }
            },
        });
    }

    async onCloseStudio() {
        await this.studio.leave();
    }
}
