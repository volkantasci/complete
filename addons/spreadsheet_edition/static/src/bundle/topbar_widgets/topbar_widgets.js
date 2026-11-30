// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component, proxy } from "@odoo/owl";
import { SpreadsheetShareButton } from "@spreadsheet/components/share_button/share_button";
import { getFacetInfo as resolveFilterFacet } from "@spreadsheet/global_filters/helpers";
import { _t } from "@web/core/l10n/translation";

const topbarWidgets = oSpreadsheet.registries.topbarComponentRegistry;
const SidePanelStateStore = oSpreadsheet.stores.SidePanelStore;
const readStore = oSpreadsheet.stores.useStore;

export class CollaborativeStatusWidget extends Component {
    static template = "spreadsheet_edition.CollaborativeStatusWidget";

    setup() {
        this.state = proxy({ overflowOpen: false });
    }

    toggleOverflow() {
        this.state.overflowOpen = !this.state.overflowOpen;
    }

    get otherClients() {
        const getters = this.env.model.getters;
        const me = getters.getClient ? getters.getClient() : null;
        const connected = getters.getConnectedClients ? getters.getConnectedClients() : [];
        return connected.filter((c) => !me || c.id !== me.id);
    }

    get visibleClients() {
        return this.otherClients.slice(0, 10);
    }

    get extraClients() {
        return this.otherClients.slice(10);
    }

    getClientInitials(client) {
        return String(client.name || "?")
            .trim()
            .split(/\s+/)
            .map((w) => w[0] || "")
            .join("")
            .slice(0, 2)
            .toUpperCase();
    }

    getClientAvatarUrl(client) {
        return client.userId ? `/web/image/res.users/${client.userId}/avatar_128` : "";
    }

    jumpToClient(client) {
        if (!client || !client.position) {
            return;
        }
        const { sheetId, col, row } = client.position;
        const curSheet = this.env.model.getters.getActiveSheetId();
        if (sheetId && sheetId !== curSheet) {
            this.env.model.dispatch("ACTIVATE_SHEET", {
                sheetIdFrom: curSheet,
                sheetIdTo: sheetId,
            });
        }
        if (Number.isInteger(col) && Number.isInteger(row)) {
            this.env.model.selection.selectCell(col, row);
        }
        this.state.overflowOpen = false;
    }
}

export class LocaleStatusWidget extends Component {
    static template = "spreadsheet_edition.LocaleStatusWidget";

    get userLocale() {
        return this.env.model.config.custom && this.env.model.config.custom.userLocale;
    }

    get sheetLocale() {
        return this.env.model.getters.getLocale();
    }

    get isMismatched() {
        const u = this.userLocale;
        const s = this.sheetLocale;
        if (!u || !s) {
            return false;
        }
        return (
            u.dateFormat !== s.dateFormat ||
            u.decimalSeparator !== s.decimalSeparator ||
            u.thousandsSeparator !== s.thousandsSeparator
        );
    }

    get tooltipText() {
        const u = this.userLocale || {};
        const s = this.sheetLocale || {};
        return _t(
            "Workbook locale (%(sheetDate)s, decimal '%(sheetDec)s') differs from your profile locale (%(userDate)s, decimal '%(userDec)s').",
            {
                sheetDate: s.dateFormat || "",
                sheetDec: s.decimalSeparator || ".",
                userDate: u.dateFormat || "",
                userDec: u.decimalSeparator || ".",
            }
        );
    }
}

export class TopbarShareButtonWidget extends Component {
    static template = "spreadsheet_edition.TopbarShareButtonWidget";
    static components = { SpreadsheetShareButton };

    get hostAction() {
        return this.env.model.config.custom && this.env.model.config.custom.spreadsheetAction;
    }

    async onSpreadsheetShared(data, excelExport) {
        if (this.hostAction && this.hostAction.shareSpreadsheet) {
            return this.hostAction.shareSpreadsheet(data, excelExport);
        }
        return "";
    }
}

export class TopbarFiltersWidget extends Component {
    static template = "spreadsheet_edition.TopbarFiltersWidget";

    setup() {
        this.sidePanel = readStore(SidePanelStateStore);
        this.state = proxy({
            hovered: false,
            facets: [],
        });
    }

    get activeCount() {
        return this.env.model.getters.getActiveFilterCount
            ? this.env.model.getters.getActiveFilterCount()
            : 0;
    }

    get isPanelOpen() {
        return Boolean(
            this.sidePanel.isMainPanelOpen &&
                this.sidePanel.mainPanel &&
                this.sidePanel.mainPanel.componentTag === "GLOBAL_FILTERS_SIDE_PANEL"
        );
    }

    async onMouseEnter() {
        if (!this.activeCount) {
            this.state.hovered = false;
            return;
        }
        this.state.hovered = true;
        const getters = this.env.model.getters;
        const odooEnv = this.env.model.config.custom && this.env.model.config.custom.env;
        const filters = getters.getGlobalFilters ? getters.getGlobalFilters() : [];
        const facets = [];
        for (const f of filters) {
            if (!getters.isGlobalFilterActive(f.id)) {
                continue;
            }
            const val = getters.getGlobalFilterValue(f.id);
            let display = "";
            try {
                const info = await resolveFilterFacet(odooEnv || this.env, f, val, getters);
                display = (info && info.values && info.values.join(", ")) || "";
            } catch {
                display = String(val && (val.period || val.type) ? val.period || val.type : "");
            }
            facets.push({
                id: f.id,
                label: getters.dynamicTranslate ? getters.dynamicTranslate(f.label) : f.label,
                value: display,
            });
        }
        this.state.facets = facets;
    }

    onMouseLeave() {
        this.state.hovered = false;
    }

    onToggleFiltersPanel() {
        this.state.hovered = false;
        this.env.toggleSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {});
    }
}

const TOPBAR_WIDGET_DEFS = [
    [
        "collaborative_status",
        {
            component: CollaborativeStatusWidget,
            sequence: 10,
            isVisible(env) {
                const getters = env.model.getters;
                const peers = getters.getConnectedClients ? getters.getConnectedClients() : [];
                return peers.length > 1;
            },
        },
    ],
    [
        "locale_status",
        {
            component: LocaleStatusWidget,
            sequence: 12,
            isVisible(env) {
                const customCfg = env.model.config.custom;
                const userLoc = customCfg && customCfg.userLocale;
                const sheetLoc = env.model.getters.getLocale();
                if (!userLoc || !sheetLoc) {
                    return false;
                }
                return (
                    userLoc.dateFormat !== sheetLoc.dateFormat ||
                    userLoc.decimalSeparator !== sheetLoc.decimalSeparator ||
                    userLoc.thousandsSeparator !== sheetLoc.thousandsSeparator
                );
            },
        },
    ],
    [
        "share_button",
        {
            component: TopbarShareButtonWidget,
            sequence: 20,
            isVisible(env) {
                const customCfg = env.model.config.custom;
                const editor = customCfg && customCfg.spreadsheetAction;
                return Boolean(editor && editor.supportsShare && !env.isSmall);
            },
        },
    ],
    [
        "filter_component",
        {
            component: TopbarFiltersWidget,
            sequence: 30,
            isVisible(env) {
                if (env.isSmall) {
                    return false;
                }
                const getters = env.model.getters;
                if (getters.isReadonly()) {
                    return Boolean(getters.getGlobalFilters && getters.getGlobalFilters().length);
                }
                return true;
            },
        },
    ],
];

for (const [widgetKey, widgetSpec] of TOPBAR_WIDGET_DEFS) {
    topbarWidgets.add(widgetKey, widgetSpec);
}
