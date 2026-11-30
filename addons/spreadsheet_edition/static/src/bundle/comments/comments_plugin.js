// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { OdooCorePlugin } from "@spreadsheet/plugins";

const cellToXc = oSpreadsheet.helpers.toXC;
const PopoverStateStore = oSpreadsheet.stores.CellPopoverStore;

function passThroughCmd(cmd) {
    return [cmd];
}

for (const kind of ["ADD_COMMENT_THREAD", "EDIT_COMMENT_THREAD", "DELETE_COMMENT_THREAD"]) {
    oSpreadsheet.coreTypes.add(kind);
    oSpreadsheet.evaluationCommandTypes.add(kind);
    oSpreadsheet.lockedSheetAllowedCommands.add(kind);
    oSpreadsheet.registries.inverseCommandRegistry.add(kind, passThroughCmd);
    oSpreadsheet.registries.otRegistry.addTransformation(
        kind,
        ["ADD_COLUMNS_ROWS", "REMOVE_COLUMNS_ROWS"],
        (incoming) => incoming
    );
}

export class WorkbookCommentThreadsPlugin extends OdooCorePlugin {
    static getters = [
        "getCellCommentThread",
        "getSheetCommentThreads",
        "getAllCommentThreads",
        "areCommentsVisible",
    ];

    constructor(config) {
        super(config);
        this.threadsBySheet = {};
        this.commentsShown = true;
    }

    handle(cmd) {
        if (cmd.type === "ADD_COMMENT_THREAD") {
            const xc = cellToXc(cmd.col, cmd.row);
            const nextMap = { ...(this.threadsBySheet[cmd.sheetId] || {}) };
            nextMap[xc] = { threadId: cmd.threadId, isResolved: false };
            this.history.update("threadsBySheet", cmd.sheetId, nextMap);
        } else if (cmd.type === "EDIT_COMMENT_THREAD") {
            const xc = cellToXc(cmd.col, cmd.row);
            const sheetThreads = this.threadsBySheet[cmd.sheetId];
            const prev = sheetThreads && sheetThreads[xc];
            if (prev) {
                const nextMap = { ...sheetThreads };
                nextMap[xc] = {
                    threadId: cmd.threadId !== undefined ? cmd.threadId : prev.threadId,
                    isResolved:
                        cmd.isResolved !== undefined ? Boolean(cmd.isResolved) : prev.isResolved,
                };
                this.history.update("threadsBySheet", cmd.sheetId, nextMap);
            }
        } else if (cmd.type === "DELETE_COMMENT_THREAD") {
            const xc = cellToXc(cmd.col, cmd.row);
            const sheetThreads = this.threadsBySheet[cmd.sheetId];
            if (sheetThreads && sheetThreads[xc]) {
                const nextMap = { ...sheetThreads };
                delete nextMap[xc];
                this.history.update("threadsBySheet", cmd.sheetId, nextMap);
            }
        } else if (cmd.type === "TOGGLE_SHOW_COMMENTS") {
            this.commentsShown = !this.commentsShown;
        } else if (cmd.type === "DELETE_SHEET") {
            if (this.threadsBySheet[cmd.sheetId]) {
                const pruned = { ...this.threadsBySheet };
                delete pruned[cmd.sheetId];
                this.history.update("threadsBySheet", pruned);
            }
        }
    }

    getCellCommentThread({ sheetId, col, row }) {
        const xc = cellToXc(col, row);
        const sheetThreads = this.threadsBySheet[sheetId];
        const entry = sheetThreads && sheetThreads[xc];
        return entry ? { ...entry, sheetId, col, row, xc } : null;
    }

    getSheetCommentThreads(sheetId) {
        const sheetThreads = this.threadsBySheet[sheetId] || {};
        return Object.entries(sheetThreads).map(([xc, entry]) => {
            const coords = oSpreadsheet.helpers.toCartesian(xc);
            return { ...entry, sheetId, col: coords.col, row: coords.row, xc };
        });
    }

    getAllCommentThreads() {
        const collected = [];
        for (const sheetId of this.getters.getSheetIds()) {
            collected.push(...this.getSheetCommentThreads(sheetId));
        }
        return collected;
    }

    areCommentsVisible() {
        return this.commentsShown;
    }

    import(data) {
        this.threadsBySheet = {};
        if (data.comments && typeof data.comments === "object") {
            for (const [sheetId, sheetThreads] of Object.entries(data.comments)) {
                this.threadsBySheet[sheetId] = { ...sheetThreads };
            }
        }
        for (const sheet of data.sheets || []) {
            if (sheet.comments && typeof sheet.comments === "object") {
                this.threadsBySheet[sheet.id] = {
                    ...(this.threadsBySheet[sheet.id] || {}),
                    ...sheet.comments,
                };
            }
        }
    }

    export(data) {
        const out = {};
        for (const [sheetId, sheetThreads] of Object.entries(this.threadsBySheet)) {
            if (sheetThreads && Object.keys(sheetThreads).length) {
                out[sheetId] = { ...sheetThreads };
            }
        }
        if (Object.keys(out).length) {
            data.comments = out;
        }
    }
}

oSpreadsheet.registries.corePluginRegistry.add("spreadsheet_comments", WorkbookCommentThreadsPlugin);

const COMMENT_CORNER_SVG = {
    name: "COMMENT_CORNER",
    width: 10,
    height: 10,
    paths: [
        {
            fillColor: "#f59e0b",
            path: "M 0 0 L 10 0 L 10 10 Z",
        },
    ],
};

oSpreadsheet.registries.iconsOnCellRegistry.add("comment_thread", (getters, position) => {
    if (!getters.areCommentsVisible || !getters.areCommentsVisible()) {
        return undefined;
    }
    const thread = getters.getCellCommentThread && getters.getCellCommentThread(position);
    if (!thread || thread.isResolved) {
        return undefined;
    }
    return {
        type: "comment_thread",
        svg: COMMENT_CORNER_SVG,
        hoverSvg: COMMENT_CORNER_SVG,
        horizontalAlign: "right",
        size: 10,
        margin: 2,
        position,
        priority: 20,
        onClick(pos, env) {
            env.getStore(PopoverStateStore).open(pos, "CellCommentPopover");
        },
    };
});
