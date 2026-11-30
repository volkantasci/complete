// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";

const menuBarRegistry = oSpreadsheet.registries.topbarMenuRegistry;
const gridCellMenu = oSpreadsheet.registries.cellMenuRegistry;
const PopoverStoreClass = oSpreadsheet.stores.CellPopoverStore;

function getHost(env) {
    const custom = env.model.config.custom;
    return custom ? custom.spreadsheetAction : null;
}

function isDebugMode() {
    return Boolean(window.odoo && window.odoo.debug);
}

function isInternalEditor(env) {
    return Boolean(getHost(env));
}

function hasOdooLists(env) {
    const g = env.model.getters;
    return Boolean(g.getListIds && g.getListIds().length);
}

function listReinsertItems(env, mode) {
    return (env.model.getters.getListIds() || []).map((listId, idx) => ({
        id: `reinsert_${mode}_list_${listId}`,
        name: env.model.getters.getListDisplayName(listId),
        sequence: idx,
        execute() {
            const pos = env.model.getters.getActivePosition();
            const listDef = env.model.getters.getListDefinition(listId);
            env.model.dispatch("RE_INSERT_ODOO_LIST", {
                listId,
                sheetId: pos.sheetId,
                col: pos.col,
                row: pos.row,
                linesNumber: 20,
                columns: listDef.columns,
                mode,
            });
        },
    }));
}

// ---- File menu additions (matches 11-spreadsheet-file-menu.png) ----
menuBarRegistry
    .addChild("new_sheet", ["file"], {
        name: _t("New"),
        sequence: 10,
        isVisible(env) {
            const host = getHost(env);
            return Boolean(host && host.supportsNewSpreadsheet && !env.model.getters.isReadonly());
        },
        execute: (env) => getHost(env).createNewSpreadsheet(),
        icon: "spreadsheet_edition.Icon.NEW_SHEET",
    })
    .addChild("make_copy", ["file"], {
        name: _t("Make a copy"),
        sequence: 20,
        separator: true,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall,
        execute: (env) => getHost(env).makeCopy(),
        icon: "spreadsheet_edition.Icon.COPY",
    })
    .addChild("download", ["file"], {
        name: _t("Download"),
        sequence: 40,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall,
        execute: (env) => getHost(env).downloadXlsx(),
        icon: "spreadsheet_edition.Icon.DOWNLOAD",
    })
    .addChild("download_as_json", ["file"], {
        name: _t("Download as JSON"),
        sequence: 45,
        isVisible: (env) => isInternalEditor(env) && isDebugMode() && !env.isSmall,
        execute: (env) => getHost(env).downloadJson(),
        icon: "spreadsheet_edition.Icon.DOWNLOAD",
    })
    .addChild("save_as_template", ["file"], {
        name: _t("Save as template"),
        sequence: 50,
        isVisible(env) {
            const host = getHost(env);
            return Boolean(host && host.supportsSaveAsTemplate && !env.model.getters.isReadonly());
        },
        execute: (env) => getHost(env).saveAsTemplate(),
        icon: "spreadsheet_edition.Icon.COPY",
    })
    .addChild("version_history", ["file"], {
        name: _t("See version history"),
        sequence: 60,
        separator: true,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall,
        execute: (env) => getHost(env).openVersionHistory(),
        icon: "spreadsheet_edition.Icon.HISTORY",
    })
    .addChild("take_snapshot", ["file"], {
        name: _t("Snapshot"),
        sequence: 65,
        isVisible(env) {
            return (
                isInternalEditor(env) &&
                isDebugMode() &&
                !env.model.getters.isReadonly() &&
                !env.isSmall
            );
        },
        execute: (env) => getHost(env).takeSnapshot(),
        icon: "spreadsheet_edition.Icon.CAMERA",
    });

// ---- View menu additions ----
menuBarRegistry
    .addChild("view_comments", ["view", "show"], {
        name: _t("Comments"),
        sequence: 15,
        isVisible: (env) => isInternalEditor(env),
        isActive(env) {
            const g = env.model.getters;
            return Boolean(g.areCommentsVisible && g.areCommentsVisible());
        },
        execute: (env) => env.model.dispatch("TOGGLE_SHOW_COMMENTS"),
    })
    .addChild("view_all_comments", ["view"], {
        name: _t("All Comments"),
        sequence: 30,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall,
        execute: (env) => env.openSidePanel("Comments", {}),
        icon: "spreadsheet_edition.Icon.COMMENT",
    });

// ---- Insert menu additions ----
const insertRoot = menuBarRegistry.contains("insert") ? menuBarRegistry.get("insert") : null;
const existingInsertPivot =
    insertRoot && Array.isArray(insertRoot.children)
        ? insertRoot.children.find((item) => item.id === "insert_pivot")
        : null;
if (existingInsertPivot && existingInsertPivot.execute) {
    const originalPivotExecute = existingInsertPivot.execute;
    menuBarRegistry.replaceChild("insert_pivot", ["insert"], {
        ...existingInsertPivot,
        execute: undefined,
        children: [],
    });
    menuBarRegistry
        .addChild("insert_pivot_from_range", ["insert", "insert_pivot"], {
            name: _t("From range"),
            sequence: 10,
            execute: originalPivotExecute,
            isEnabled: (env) => !env.isSmall,
            icon: "spreadsheet_edition.Icon.PIVOT",
        })
        .addChild("insert_pivot_from_odoo", ["insert", "insert_pivot"], {
            name: _t("From Odoo data"),
            sequence: 20,
            isVisible(env) {
                return isInternalEditor(env) && !env.isSmall && !env.model.getters.isReadonly();
            },
            execute: (env) => env.openSidePanel("NewOdooPivotSidePanel", {}),
            icon: "spreadsheet_edition.Icon.PIVOT",
        });
} else {
    menuBarRegistry.addChild("insert_pivot_from_odoo", ["insert"], {
        name: _t("Odoo pivot"),
        sequence: 53,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall && !env.model.getters.isReadonly(),
        execute: (env) => env.openSidePanel("NewOdooPivotSidePanel", {}),
        icon: "spreadsheet_edition.Icon.PIVOT",
    });
}
menuBarRegistry
    .addChild("insert_odoo_list", ["insert"], {
        name: _t("Odoo list"),
        sequence: 54,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall && !env.model.getters.isReadonly(),
        execute: (env) => env.openSidePanel("NewOdooListSidePanel", {}),
        icon: "spreadsheet_edition.Icon.LIST",
    })
    .addChild("insert_comment", ["insert"], {
        name: _t("Insert comment"),
        sequence: 75,
        shortcut: "Ctrl+Alt+M",
        isVisible: (env) => isInternalEditor(env) && !env.isSmall && !env.model.getters.isReadonly(),
        execute(env) {
            const cellPos = env.model.getters.getActivePosition();
            env.getStore(PopoverStoreClass).open(cellPos, "CellCommentPopover");
        },
        icon: "spreadsheet_edition.Icon.COMMENT",
    });

// ---- Data menu additions ----
menuBarRegistry
    .addChild("list_data_sources", ["data"], {
        name: _t("List"),
        sequence: 52,
        isVisible: (env) => isInternalEditor(env) && !env.isSmall && hasOdooLists(env),
        children: [
            (env) =>
                (env.model.getters.getListIds() || []).map((listId, idx) => ({
                    id: `odoo_list_${listId}`,
                    name: env.model.getters.getListDisplayName(listId),
                    sequence: idx,
                    execute: () => env.openSidePanel("LIST_PROPERTIES_PANEL", { listId }),
                })),
        ],
        icon: "spreadsheet_edition.Icon.LIST",
    })
    .addChild("chart_data_sources", ["data"], {
        name: _t("Charts"),
        sequence: 54,
        isVisible(env) {
            const g = env.model.getters;
            return isInternalEditor(env) && !env.isSmall && Boolean(g.getOdooChartIds && g.getOdooChartIds().length);
        },
        children: [
            (env) =>
                (env.model.getters.getOdooChartIds() || []).map((chartId, idx) => ({
                    id: `odoo_chart_${chartId}`,
                    name: env.model.getters.getOdooChartDisplayName(chartId),
                    sequence: idx,
                    execute() {
                        const g = env.model.getters;
                        const figId = g.getFigureIdFromChartId ? g.getFigureIdFromChartId(chartId) : chartId;
                        const figSheet = g.getFigureSheetId ? g.getFigureSheetId(figId) : null;
                        const activeSheet = g.getActiveSheetId();
                        if (figSheet && figSheet !== activeSheet) {
                            env.model.dispatch("ACTIVATE_SHEET", {
                                sheetIdFrom: activeSheet,
                                sheetIdTo: figSheet,
                            });
                        }
                        if (figId) {
                            env.model.dispatch("SELECT_FIGURE", { figureId: figId });
                        }
                        env.openSidePanel("ChartPanel", {});
                    },
                })),
        ],
        icon: "spreadsheet_edition.Icon.CHART",
    })
    .addChild("refresh_all_data", ["data"], {
        name: _t("Refresh all data"),
        sequence: 58,
        separator: true,
        isVisible: (env) => isInternalEditor(env),
        execute(env) {
            const g = env.model.getters;
            for (const pid of (g.getPivotIds && g.getPivotIds()) || []) {
                env.model.dispatch("REFRESH_PIVOT", { id: pid });
            }
            for (const lid of (g.getListIds && g.getListIds()) || []) {
                const listDs = g.getListDataSource && g.getListDataSource(lid);
                if (listDs && listDs.load) {
                    listDs.load({ reload: true });
                }
            }
            for (const cid of (g.getOdooChartIds && g.getOdooChartIds()) || []) {
                const chartDs = g.getChartDataSource && g.getChartDataSource(cid);
                if (chartDs && chartDs.load) {
                    chartDs.load({ reload: true });
                }
            }
        },
        icon: "spreadsheet_edition.Icon.REFRESH",
    })
    .addChild("reinsert_dynamic_list", ["data"], {
        name: _t("Re-insert dynamic list"),
        sequence: 62,
        isVisible: (env) => isInternalEditor(env) && !env.model.getters.isReadonly() && hasOdooLists(env),
        children: [(env) => listReinsertItems(env, "dynamic")],
    })
    .addChild("reinsert_static_list", ["data"], {
        name: _t("Re-insert static list"),
        sequence: 64,
        isVisible: (env) => isInternalEditor(env) && !env.model.getters.isReadonly() && hasOdooLists(env),
        children: [(env) => listReinsertItems(env, "static")],
    });

// ---- Help menu ----
if (!menuBarRegistry.contains("help")) {
    menuBarRegistry.add("help", { name: _t("Help"), sequence: 70 });
}
menuBarRegistry
    .addChild("help_documentation", ["help"], {
        name: _t("Documentation"),
        sequence: 10,
        execute() {
            window.open(
                "https://www.odoo.com/documentation/latest/applications/productivity/spreadsheet.html",
                "_blank",
                "noopener"
            );
        },
        icon: "spreadsheet_edition.Icon.HELP",
    })
    .addChild("help_quick_access", ["help"], {
        name: _t("Quick access"),
        sequence: 20,
        shortcut: "Ctrl+K",
        execute(env) {
            const custom = env.model.config.custom;
            const cmdSvc = custom && custom.env && custom.env.services && custom.env.services.command;
            if (cmdSvc) {
                cmdSvc.openMainPalette();
            }
        },
        icon: "spreadsheet_edition.Icon.SEARCH",
    });

// ---- Cell Context Menu Additions ----
gridCellMenu
    .add("insert_comment_cell", {
        name: _t("Insert comment"),
        sequence: 165,
        shortcut: "Ctrl+Alt+M",
        isVisible: (env) => isInternalEditor(env) && !env.isSmall && !env.model.getters.isReadonly(),
        execute(env) {
            const cellPos = env.model.getters.getActivePosition();
            env.getStore(PopoverStoreClass).open(cellPos, "CellCommentPopover");
        },
        icon: "spreadsheet_edition.Icon.COMMENT",
    })
    .add("set_as_global_filter", {
        name: _t("Set as filter"),
        sequence: 178,
        isVisible(env) {
            if (!isInternalEditor(env) || env.model.getters.isReadonly()) {
                return false;
            }
            const cellPos = env.model.getters.getActivePosition();
            const g = env.model.getters;
            return Boolean(g.getPivotIdFromPosition && g.getPivotIdFromPosition(cellPos));
        },
        execute: (env) => env.openSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {}),
        icon: "spreadsheet_edition.Icon.FILTER",
    })
    .add("list_sort_menu", {
        name: _t("Sort list"),
        sequence: 195,
        isVisible(env) {
            if (!isInternalEditor(env) || env.model.getters.isReadonly()) {
                return false;
            }
            const cellPos = env.model.getters.getActivePosition();
            const g = env.model.getters;
            return Boolean(g.getListIdFromPosition && g.getListIdFromPosition(cellPos));
        },
        children: [
            {
                id: "list_sort_asc",
                name: _t("Ascending"),
                sequence: 10,
                execute: (env) => applyActiveListSort(env, true),
            },
            {
                id: "list_sort_desc",
                name: _t("Descending"),
                sequence: 20,
                execute: (env) => applyActiveListSort(env, false),
            },
            {
                id: "list_sort_none",
                name: _t("No sorting"),
                sequence: 30,
                execute: (env) => applyActiveListSort(env, null),
            },
        ],
    })
    .add("list_see_properties", {
        name: _t("See list properties"),
        sequence: 205,
        isVisible(env) {
            if (!isInternalEditor(env) || env.isSmall) {
                return false;
            }
            const cellPos = env.model.getters.getActivePosition();
            const g = env.model.getters;
            return Boolean(g.getListIdFromPosition && g.getListIdFromPosition(cellPos));
        },
        execute(env) {
            const cellPos = env.model.getters.getActivePosition();
            const listId = env.model.getters.getListIdFromPosition(cellPos);
            if (listId) {
                env.openSidePanel("LIST_PROPERTIES_PANEL", { listId });
            }
        },
        icon: "spreadsheet_edition.Icon.COG",
    });

function applyActiveListSort(env, ascending) {
    const cellPos = env.model.getters.getActivePosition();
    const listId = env.model.getters.getListIdFromPosition(cellPos);
    if (!listId) {
        return;
    }
    const listDef = env.model.getters.getListDefinition(listId);
    const cellObj = env.model.getters.getCell(cellPos);
    const listDs =
        env.model.getters.getListDataSource && env.model.getters.getListDataSource(listId);
    const parsedMatch =
        cellObj &&
        cellObj.content &&
        cellObj.content.match(/ODOO\.LIST(?:\.HEADER|\.VALUE)?\([^,]+,(?:[^,]+,)?\s*"([^"]+)"/);
    const colField = (parsedMatch && parsedMatch[1]) || (listDef.columns[0] && listDef.columns[0].name);
    if (!colField) {
        return;
    }
    const orderBy = ascending === null ? [] : [{ name: colField, asc: Boolean(ascending) }];
    env.model.dispatch("UPDATE_ODOO_LIST", { listId, list: { ...listDef, orderBy } });
    if (listDs && listDs.load) {
        listDs.load({ reload: true });
    }
}
