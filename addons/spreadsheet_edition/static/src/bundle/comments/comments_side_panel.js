// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component, proxy } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";

const PopoverStateStore = oSpreadsheet.stores.CellPopoverStore;

export class CommentsSidePanel extends Component {
    static template = "spreadsheet_edition.CommentsSidePanel";
    static components = { Dropdown, DropdownItem };

    setup() {
        this.state = proxy({
            filterMode: "all_sheets",
        });
    }

    onFilterModeChange(ev) {
        this.state.filterMode = ev.target.value;
    }

    get isReadonly() {
        return Boolean(this.env.model.getters.isReadonly());
    }

    get activePosition() {
        return this.env.model.getters.getActivePosition();
    }

    get sheetSections() {
        const g = this.env.model.getters;
        const activeId = g.getActiveSheetId();
        const targetSheets = this.state.filterMode === "active_sheet" ? [activeId] : g.getSheetIds();

        return targetSheets.map((sheetId) => {
            let list = g.getSheetCommentThreads ? g.getSheetCommentThreads(sheetId) : [];
            if (this.state.filterMode === "unresolved") {
                list = list.filter((th) => !th.isResolved);
            } else if (this.state.filterMode === "resolved") {
                list = list.filter((th) => th.isResolved);
            }
            const total = list.length;
            return {
                sheetId,
                sheetName: g.getSheetName(sheetId),
                threads: list,
                countLabel: total === 1 ? _t("1 thread") : _t("%s threads", total),
            };
        });
    }

    isActiveThread(thread) {
        const pos = this.activePosition;
        return pos.sheetId === thread.sheetId && pos.col === thread.col && pos.row === thread.row;
    }

    onSelectThread(thread) {
        const currentSheet = this.env.model.getters.getActiveSheetId();
        if (currentSheet !== thread.sheetId) {
            this.env.model.dispatch("ACTIVATE_SHEET", {
                sheetIdFrom: currentSheet,
                sheetIdTo: thread.sheetId,
            });
        }
        this.env.model.selection.selectCell(thread.col, thread.row);
        const popovers = this.env.getStore(PopoverStateStore);
        popovers.open({ col: thread.col, row: thread.row }, "CellCommentPopover");
    }

    onToggleResolve(thread) {
        const nextResolved = !thread.isResolved;
        this.env.model.dispatch("EDIT_COMMENT_THREAD", {
            sheetId: thread.sheetId,
            col: thread.col,
            row: thread.row,
            isResolved: nextResolved,
        });
    }

    onDeleteThread(thread) {
        this.env.model.dispatch("DELETE_COMMENT_THREAD", {
            sheetId: thread.sheetId,
            col: thread.col,
            row: thread.row,
        });
    }
}

oSpreadsheet.registries.sidePanelRegistry.add("Comments", {
    title: _t("Comments"),
    Body: CommentsSidePanel,
});
