// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { helpers, registries } from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const { sidePanelRegistry } = registries;
const nextPivotUuid = () => helpers.UuidGenerator.uuidv4();

export class NewOdooPivotSidePanel extends Component {
    static template = "spreadsheet_edition.NewOdooPivotSidePanel";

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            models: [],
            search: "",
            selectedModel: "",
            selectedLabel: "",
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

    onPickModel(m) {
        this.state.selectedModel = m.model;
        this.state.selectedLabel = m.name;
    }

    onInsertPivot() {
        if (!this.state.selectedModel) {
            return;
        }
        const pivotId = nextPivotUuid();
        const pos = this.env.model.getters.getActivePosition();
        this.env.model.dispatch("ADD_PIVOT", {
            pivotId,
            pivot: {
                type: "ODOO",
                name: this.state.selectedLabel || this.state.selectedModel,
                model: this.state.selectedModel,
                domain: [],
                context: {},
                columns: [],
                rows: [],
                measures: [{ id: "__count", fieldName: "__count" }],
            },
        });
        const formulaId = this.env.model.getters.getPivotFormulaId(pivotId);
        this.env.model.dispatch("UPDATE_CELL", {
            sheetId: pos.sheetId,
            col: pos.col,
            row: pos.row,
            content: `=PIVOT(${formulaId})`,
        });
        this.env.openSidePanel("PivotSidePanel", { pivotId });
    }
}

sidePanelRegistry.add("NewOdooPivotSidePanel", {
    title: _t("New Odoo Pivot"),
    Body: NewOdooPivotSidePanel,
});
