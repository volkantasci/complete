// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { FilterValue } from "@spreadsheet/global_filters/components/filter_value/filter_value";
import {
    getDefaultValue,
    getEmptyFilterValue,
    getFilterTypeOperators,
    globalFieldMatchingRegistry,
} from "@spreadsheet/global_filters/helpers";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { getOperatorLabel } from "@web/core/tree_editor/tree_editor_operator_editor";
import { useService } from "@web/core/utils/hooks";

const EDITOR_PANEL_BY_KIND = new Map([
    ["date", "DATE_FILTER_SIDE_PANEL"],
    ["relation", "RELATION_FILTER_SIDE_PANEL"],
    ["text", "TEXT_FILTER_SIDE_PANEL"],
    ["boolean", "BOOLEAN_FILTERS_SIDE_PANEL"],
    ["selection", "SELECTION_FILTERS_SIDE_PANEL"],
    ["numeric", "NUMERIC_FILTERS_SIDE_PANEL"],
]);

const ICON_BY_KIND = {
    date: "calendar_today",
    relation: "link",
    text: "text_fields",
    boolean: "toggle_on",
    selection: "arrow_drop_down_circle",
    numeric: "tag",
};

export class WorkbookFiltersPanel extends Component {
    static template = "spreadsheet_edition.GlobalFiltersSidePanel";
    static components = { Dropdown, DropdownItem, FilterValue };

    setup() {
        this.fieldsSvc = useService("field");
        this.panelState = proxy({
            dragSourceId: null,
            dragTargetId: null,
            recommended: [],
        });

        onWillStart(async () => {
            await this._computeRecommendedFilters();
        });
    }

    get lockedWorkbook() {
        return Boolean(this.env.model.getters.isReadonly());
    }

    get filterList() {
        const getters = this.env.model.getters;
        return getters.getGlobalFilters ? getters.getGlobalFilters() : [];
    }

    get hasOdooSources() {
        const getters = this.env.model.getters;
        const nPivots = ((getters.getPivotIds && getters.getPivotIds()) || []).length;
        const nLists = ((getters.getListIds && getters.getListIds()) || []).length;
        const nCharts = ((getters.getOdooChartIds && getters.getOdooChartIds()) || []).length;
        return nPivots + nLists + nCharts > 0;
    }

    get filterCreationGrid() {
        const hasSources = this.hasOdooSources;
        return [
            { type: "date", label: _t("Date"), icon: ICON_BY_KIND.date, show: true },
            { type: "relation", label: _t("Relation"), icon: ICON_BY_KIND.relation, show: hasSources },
            { type: "text", label: _t("Text"), icon: ICON_BY_KIND.text, show: true },
            { type: "boolean", label: _t("Yes/No"), icon: ICON_BY_KIND.boolean, show: true },
            { type: "selection", label: _t("Selection"), icon: ICON_BY_KIND.selection, show: hasSources },
            { type: "numeric", label: _t("Numeric"), icon: ICON_BY_KIND.numeric, show: true },
        ].filter((entry) => entry.show);
    }

    iconForType(kind) {
        return ICON_BY_KIND[kind] || "filter_list";
    }

    translatedLabel(flt) {
        const getters = this.env.model.getters;
        return getters.dynamicTranslate ? getters.dynamicTranslate(flt.label) : flt.label;
    }

    currentValueOf(flt) {
        return this.env.model.getters.getGlobalFilterValue(flt.id);
    }

    operatorsFor(flt) {
        if (flt.type === "date") {
            return [];
        }
        try {
            const rawOps = getFilterTypeOperators(flt.type) || [];
            return rawOps.map((op) =>
                typeof op === "string"
                    ? { value: op, label: getOperatorLabel(op) || op }
                    : op
            );
        } catch {
            return [];
        }
    }

    activeOperator(flt) {
        const val = this.currentValueOf(flt);
        if (val && val.operator) {
            return val.operator;
        }
        try {
            return getDefaultValue(flt.type).operator || "";
        } catch {
            return "";
        }
    }

    changeOperator(flt, ev) {
        const nextOp = ev.target.value;
        const curVal = this.currentValueOf(flt);
        const updated = curVal ? { ...curVal, operator: nextOp } : getEmptyFilterValue(flt, nextOp);
        this.applyFilterValue(flt.id, updated);
    }

    applyFilterValue(filterId, value) {
        this.env.model.dispatch("SET_GLOBAL_FILTER_VALUE", { id: filterId, value });
    }

    openFilterEditor(flt) {
        const panelTag = EDITOR_PANEL_BY_KIND.get(flt.type) || "TEXT_FILTER_SIDE_PANEL";
        this.env.openSidePanel(panelTag, { id: flt.id, type: flt.type });
    }

    deleteFilter(flt) {
        this.env.model.dispatch("REMOVE_GLOBAL_FILTER", { id: flt.id });
    }

    createFilter(kind) {
        const panelTag = EDITOR_PANEL_BY_KIND.get(kind) || "TEXT_FILTER_SIDE_PANEL";
        this.env.openSidePanel(panelTag, { id: null, type: kind });
    }

    beginDrag(flt, ev) {
        if (this.lockedWorkbook) {
            return;
        }
        this.panelState.dragSourceId = flt.id;
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("text/plain", flt.id);
        }
    }

    hoverDrag(flt, ev) {
        if (!this.panelState.dragSourceId || this.panelState.dragSourceId === flt.id) {
            return;
        }
        ev.preventDefault();
        this.panelState.dragTargetId = flt.id;
    }

    completeDrop(targetFlt, ev) {
        ev.preventDefault();
        const movedId = this.panelState.dragSourceId;
        this.panelState.dragSourceId = null;
        this.panelState.dragTargetId = null;
        if (!movedId || movedId === targetFlt.id) {
            return;
        }
        const items = this.filterList;
        const srcPos = items.findIndex((f) => f.id === movedId);
        const dstPos = items.findIndex((f) => f.id === targetFlt.id);
        if (srcPos >= 0 && dstPos >= 0 && srcPos !== dstPos) {
            const shift = dstPos - srcPos;
            this.env.model.dispatch("MOVE_GLOBAL_FILTER", { id: movedId, delta: shift });
        }
    }

    cancelDrag() {
        this.panelState.dragSourceId = null;
        this.panelState.dragTargetId = null;
    }

    async _computeRecommendedFilters() {
        if (this.lockedWorkbook || !this.hasOdooSources) {
            return;
        }
        const getters = this.env.model.getters;
        const seenRelations = new Set(
            this.filterList.filter((f) => f.type === "relation").map((f) => f.modelName)
        );
        const sourceModels = new Set();
        for (const matcher of globalFieldMatchingRegistry.getAll()) {
            for (const dsId of matcher.getIds(getters)) {
                const resModel = matcher.getModel(getters, dsId);
                if (resModel) {
                    sourceModels.add(resModel);
                }
            }
        }
        const candidates = [];
        const priorityFields = new Set([
            "partner_id",
            "user_id",
            "team_id",
            "company_id",
            "country_id",
            "categ_id",
            "product_id",
        ]);
        for (const resModel of sourceModels) {
            let fieldMap;
            try {
                fieldMap = await this.fieldsSvc.loadFields(resModel);
            } catch {
                continue;
            }
            for (const [fname, meta] of Object.entries(fieldMap || {})) {
                if (
                    meta.type === "many2one" &&
                    meta.store &&
                    meta.relation &&
                    priorityFields.has(fname) &&
                    !seenRelations.has(meta.relation)
                ) {
                    seenRelations.add(meta.relation);
                    candidates.push({
                        label: meta.string || fname,
                        modelName: meta.relation,
                        fieldName: fname,
                        sourceModel: resModel,
                    });
                }
            }
            if (candidates.length >= 6) {
                break;
            }
        }
        this.panelState.recommended = candidates.slice(0, 6);
    }

    addRecommendedFilter(rec) {
        const getters = this.env.model.getters;
        const newId = oSpreadsheet.helpers.UuidGenerator.uuidv4();
        const commandPayload = {
            filter: {
                id: newId,
                type: "relation",
                label: rec.label,
                modelName: rec.modelName,
            },
        };
        for (const matcherKey of globalFieldMatchingRegistry.getKeys()) {
            const matcher = globalFieldMatchingRegistry.get(matcherKey);
            const bindings = {};
            for (const dsId of matcher.getIds(getters)) {
                if (matcher.getModel(getters, dsId) === rec.sourceModel) {
                    bindings[dsId] = { chain: rec.fieldName, type: "many2one" };
                }
            }
            if (Object.keys(bindings).length) {
                commandPayload[matcherKey] = bindings;
            }
        }
        this.env.model.dispatch("ADD_GLOBAL_FILTER", commandPayload);
        this.panelState.recommended = this.panelState.recommended.filter(
            (item) => item.modelName !== rec.modelName
        );
    }
}

oSpreadsheet.registries.sidePanelRegistry.add("GLOBAL_FILTERS_SIDE_PANEL", {
    title: _t("Filters"),
    Body: WorkbookFiltersPanel,
});
