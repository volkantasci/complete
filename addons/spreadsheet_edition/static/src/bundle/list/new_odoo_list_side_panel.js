// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registries } from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const { sidePanelRegistry } = registries;

export class NewOdooListSidePanel extends Component {
    static template = "spreadsheet_edition.NewOdooListSidePanel";

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            models: [],
            search: "",
            selectedModel: "",
            selectedLabel: "",
            linesNumber: 20,
        });

        onWillStart(async () => {
            this.state.models = await this.orm.searchRead(
                "ir.model",
                [["transient", "=", false]],
                ["model", "name"],
                { limit: 150, order: "name asc" }
            );
        });
    }

    get filteredModels() {
        const q = (this.state.search || "").trim().toLowerCase();
        if (!q) {
            return this.state.models;
        }
        return this.state.models.filter(
            (m) => m.name.toLowerCase().includes(q) || m.model.toLowerCase().includes(q)
        );
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
    }

    onLinesNumberInput(ev) {
        const parsed = parseInt(ev.target.value, 10);
        this.state.linesNumber = Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
    }

    onPickModel(m) {
        this.state.selectedModel = m.model;
        this.state.selectedLabel = m.name;
    }

    onInsertList() {
        if (!this.state.selectedModel) {
            return;
        }
        const listId = this.env.model.getters.getNextListId();
        const pos = this.env.model.getters.getActivePosition();
        this.env.model.dispatch("INSERT_ODOO_LIST", {
            listId,
            definition: {
                name: this.state.selectedLabel || this.state.selectedModel,
                model: this.state.selectedModel,
                domain: [],
                context: {},
                columns: [{ name: "display_name", type: "char" }],
                orderBy: [],
            },
            sheetId: pos.sheetId,
            col: pos.col,
            row: pos.row,
            linesNumber: Math.max(1, parseInt(this.state.linesNumber, 10) || 20),
            mode: "dynamic",
        });
        this.env.openSidePanel("LIST_PROPERTIES_PANEL", { listId });
    }
}

sidePanelRegistry.add("NewOdooListSidePanel", {
    title: _t("New Odoo List"),
    Body: NewOdooListSidePanel,
});
