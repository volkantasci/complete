// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";
import { canInsertInSpreadsheet, openSpreadsheetSelector } from "./insert_helpers";

patch(ListController.prototype, {
    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems(...arguments);
        items.insertInSpreadsheet = {
            isAvailable: () => canInsertInSpreadsheet(),
            sequence: 25,
            icon: "table_chart",
            description: _t("Insert in spreadsheet"),
            callback: () => this._onInsertSelectedListInSpreadsheet(),
        };
        return items;
    },

    _onInsertSelectedListInSpreadsheet() {
        const root = this.model.root;
        const selectedIds = root.selection.map((r) => r.resId).filter(Boolean);
        const domain = root.isDomainSelected
            ? this.props.domain || []
            : [["id", "in", selectedIds]];
        const columns = (this.archInfo.columns || [])
            .filter((col) => col.type === "field" && col.widget !== "handle" && col.name)
            .map((col) => ({
                name: col.name,
                type: (this.props.fields[col.name] && this.props.fields[col.name].type) || "char",
            }));
        const displayName =
            (this.env.config && this.env.config.getDisplayName && this.env.config.getDisplayName()) ||
            _t("List");

        openSpreadsheetSelector({
            env: this.env,
            dialogService: this.dialogService,
            actionService: this.actionService,
            orm: this.orm,
            type: "LIST",
            name: displayName,
            threshold: Math.max(selectedIds.length || 20, 1),
            buildInitParams: ({ name, threshold }) => ({
                name,
                model: this.props.resModel,
                domain,
                context: this.props.context || {},
                columns: columns.length ? columns : [{ name: "display_name", type: "char" }],
                orderBy: (root.orderBy || []).map((o) => ({
                    name: o.name,
                    asc: Boolean(o.asc),
                })),
                linesNumber: threshold,
            }),
        });
    },
});

patch(KanbanController.prototype, {
    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems(...arguments);
        items.insertInSpreadsheet = {
            isAvailable: () => canInsertInSpreadsheet(),
            sequence: 25,
            icon: "table_chart",
            description: _t("Spreadsheet"),
            callback: () => this._onInsertSelectedKanbanInSpreadsheet(),
        };
        return items;
    },

    _onInsertSelectedKanbanInSpreadsheet() {
        const root = this.model.root;
        const selectedIds = root.selection.map((r) => r.resId).filter(Boolean);
        const domain = root.isDomainSelected
            ? this.props.domain || []
            : [["id", "in", selectedIds]];
        const fields = this.props.fields || {};
        const fieldNames = Object.keys(this.archInfo.fieldNodes || {}).filter(
            (fname) => fields[fname] && fields[fname].type !== "binary"
        );
        const columns = (fieldNames.length ? fieldNames.slice(0, 6) : ["display_name"]).map(
            (name) => ({
                name,
                type: (fields[name] && fields[name].type) || "char",
            })
        );
        const displayName =
            (this.env.config && this.env.config.getDisplayName && this.env.config.getDisplayName()) ||
            _t("Records");

        openSpreadsheetSelector({
            env: this.env,
            dialogService: this.dialogService,
            actionService: this.actionService,
            orm: this.orm,
            type: "LIST",
            name: displayName,
            threshold: Math.max(selectedIds.length || 20, 1),
            buildInitParams: ({ name, threshold }) => ({
                name,
                model: this.props.resModel,
                domain,
                context: this.props.context || {},
                columns,
                orderBy: [],
                linesNumber: threshold,
            }),
        });
    },
});
