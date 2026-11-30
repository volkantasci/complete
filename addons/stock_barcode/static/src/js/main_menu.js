// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillDestroy, onWillStart, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { playBarcodeSound, triggerHapticAndFlash } from "./barcode_sound";

export class StockBarcodeMainMenu extends Component {
    static template = "stock_barcode.MainMenu";
    props = useProps(standardActionServiceProps);

    setup() {
        this.action = useService("action");
        this.notification = useService("notification");
        this.barcodePlugin = usePlugin(BarcodePlugin);
        this.rootRef = signal(null);

        const isStandalone =
            typeof window !== "undefined" &&
            window.matchMedia &&
            window.matchMedia("(display-mode: standalone)").matches;

        this.state = proxy({
            groups: { locations: true, package: true, tracking: true, uom: true },
            playSound: true,
            quantCount: 0,
            showDemoBanner: true,
            showDismissConfirm: false,
            scannerOpen: false,
            manualCode: "",
            isMobile: typeof window !== "undefined" && window.innerWidth < 768,
            isStandalone,
            canInstallPwa: false,
        });

        this.deferredInstallPrompt = null;
        this._onResize = () => {
            this.state.isMobile = window.innerWidth < 768;
        };
        this._onBeforeInstall = (ev) => {
            ev.preventDefault();
            this.deferredInstallPrompt = ev;
            this.state.canInstallPwa = !this.state.isStandalone;
        };
        this._onBarcodeScanned = (ev) => {
            const code = ev.detail && ev.detail.barcode;
            if (code) {
                this.handleScan(code);
            }
        };

        onWillStart(async () => {
            await this.loadMenuData();
        });

        onMounted(() => {
            window.addEventListener("resize", this._onResize);
            window.addEventListener("beforeinstallprompt", this._onBeforeInstall);
            this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onBarcodeScanned);
        });

        onWillDestroy(() => {
            window.removeEventListener("resize", this._onResize);
            window.removeEventListener("beforeinstallprompt", this._onBeforeInstall);
            this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onBarcodeScanned);
        });
    }

    async loadMenuData() {
        try {
            const info = await rpc("/stock_barcode/get_main_menu_data", {});
            this.state.groups = info.groups || this.state.groups;
            this.state.playSound = info.play_sound !== false;
            this.state.quantCount = info.quant_count || 0;
            this.state.showDemoBanner = Boolean(info.show_demo_banner);
        } catch {
            // Keep safe defaults
        }
    }

    openAppLauncher() {
        if (this.env.services && this.env.services.home_menu) {
            this.env.services.home_menu.toggle(true);
            return;
        }
        window.location.href = "/odoo";
    }

    async installPwa() {
        if (!this.deferredInstallPrompt) {
            return;
        }
        this.deferredInstallPrompt.prompt();
        await this.deferredInstallPrompt.userChoice;
        this.deferredInstallPrompt = null;
        this.state.canInstallPwa = false;
    }

    logout() {
        window.location.href = "/web/session/logout";
    }

    requestDismissBanner() {
        this.state.showDismissConfirm = true;
    }

    cancelDismissBanner() {
        this.state.showDismissConfirm = false;
    }

    async confirmDismissBanner() {
        await rpc("/stock_barcode/rid_of_message_demo_barcodes", {});
        this.state.showDemoBanner = false;
        this.state.showDismissConfirm = false;
    }

    toggleManualScanner() {
        this.state.scannerOpen = !this.state.scannerOpen;
        this.state.manualCode = "";
    }

    onManualInput(ev) {
        this.state.manualCode = ev.target.value;
    }

    async onManualSubmit(ev) {
        ev.preventDefault();
        const code = (this.state.manualCode || "").trim();
        if (!code) {
            return;
        }
        this.state.manualCode = "";
        this.state.scannerOpen = false;
        await this.handleScan(code);
    }

    async handleScan(barcode) {
        const res = await rpc("/stock_barcode/scan_from_main_menu", { barcode });
        if (res && res.action) {
            playBarcodeSound("success", !this.state.playSound);
            triggerHapticAndFlash(this.rootRef());
            await this.action.doAction(res.action);
        } else if (res && res.warning) {
            playBarcodeSound("error", !this.state.playSound);
            this.notification.add(res.warning, { type: "danger" });
        }
    }

    async openOperations() {
        await this.action.doAction("stock_barcode.stock_picking_type_action_kanban");
    }

    async openInventory() {
        await this.action.doAction("stock_barcode.stock_barcode_inventory_client_action");
    }
}

registry.category("actions").add("stock_barcode_main_menu", StockBarcodeMainMenu);
