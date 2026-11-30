// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { components, helpers, registries } from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { DefaultDateValue } from "@spreadsheet/global_filters/components/default_date_value/default_date_value";
import { globalFieldMatchingRegistry } from "@spreadsheet/global_filters/helpers";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const { sidePanelRegistry } = registries;
const { Section, SidePanelCollapsible } = components;
const buildFilterUuid = () => helpers.UuidGenerator.uuidv4();

const COMPATIBLE_TYPES = {
    date: ["date", "datetime"],
    relation: ["many2one", "many2many", "one2many"],
    text: ["char", "text", "selection"],
    boolean: ["boolean"],
    selection: ["selection"],
    numeric: ["integer", "float", "monetary"],
};

const DATE_OFFSETS = [
    { value: 0, label: _t("No offset") },
    { value: -1, label: _t("Previous period (-1)") },
    { value: -2, label: _t("2 periods ago (-2)") },
    { value: 1, label: _t("Next period (+1)") },
];

export class GlobalFilterEditorSidePanel extends Component {
    static template = "spreadsheet_edition.GlobalFilterEditorSidePanel";
    static components = { DefaultDateValue, Section, SidePanelCollapsible };

    props = useProps({
        id: t.any().optional(),
        type: t.string(),
        onCloseSidePanel: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.fieldService = useService("field");
        this.dateOffsets = DATE_OFFSETS;

        const existing = this.props.id
            ? this.env.model.getters.getGlobalFilter(this.props.id)
            : null;
        this.isEdit = Boolean(existing);

        this.state = proxy({
            label: existing ? existing.label : "",
            defaultValue: existing ? existing.defaultValue : undefined,
            modelName: existing ? existing.modelName || "" : "",
            resModel: existing ? existing.resModel || "" : "",
            selectionField: existing ? existing.selectionField || "" : "",
            fieldMatchings: {}, // { [matcherKey]: { [dsId]: { chain, type, offset } } }
            dataSources: [],
            availableModels: [],
            errorMessage: "",
        });

        onWillStart(async () => {
            await this._loadDataSourceFields(existing);
        });
    }

    async _loadDataSourceFields(existing) {
        const getters = this.env.model.getters;
        const allowedTypes = COMPATIBLE_TYPES[this.props.type] || [];
        const sources = [];
        const modelSet = new Set();

        for (const matcherKey of globalFieldMatchingRegistry.getKeys()) {
            const matcher = globalFieldMatchingRegistry.get(matcherKey);
            this.state.fieldMatchings[matcherKey] = {};
            for (const dsId of matcher.getIds(getters)) {
                const modelName = matcher.getModel(getters, dsId);
                if (!modelName) {
                    continue;
                }
                modelSet.add(modelName);
                let fields = {};
                try {
                    fields = await this.fieldService.loadFields(modelName);
                } catch {
                    fields = {};
                }
                const compatible = Object.entries(fields)
                    .filter(([, fdef]) => allowedTypes.includes(fdef.type) && fdef.store !== false)
                    .map(([name, fdef]) => ({
                        name,
                        string: fdef.string || name,
                        type: fdef.type,
                        relation: fdef.relation || "",
                    }))
                    .sort((a, b) => a.string.localeCompare(b.string));

                const currentMatch = existing
                    ? matcher.getFieldMatching(getters, dsId, existing.id) || {}
                    : {};
                this.state.fieldMatchings[matcherKey][dsId] = {
                    chain: currentMatch.chain || "",
                    type: currentMatch.type || "",
                    offset: currentMatch.offset || 0,
                };
                sources.push({
                    matcherKey,
                    dsId,
                    name: matcher.getDisplayName ? matcher.getDisplayName(getters, dsId) : `${matcherKey} #${dsId}`,
                    modelName,
                    compatibleFields: compatible,
                });
            }
        }
        this.state.dataSources = sources;

        // Collect candidate relation models for Relation filters
        if (this.props.type === "relation") {
            const relModels = new Map();
            for (const src of sources) {
                for (const f of src.compatibleFields) {
                    if (f.relation && !relModels.has(f.relation)) {
                        relModels.set(f.relation, f.relation);
                    }
                }
            }
            this.state.availableModels = Array.from(relModels.keys()).sort();
            if (!this.state.modelName && this.state.availableModels.length) {
                this.state.modelName = this.state.availableModels[0];
            }
        }
        if (this.props.type === "selection") {
            this.state.availableModels = Array.from(modelSet).sort();
            if (!this.state.resModel && this.state.availableModels.length) {
                this.state.resModel = this.state.availableModels[0];
            }
        }
    }

    onLabelInput(ev) {
        this.state.label = ev.target.value;
    }

    onModelNameInput(ev) {
        this.state.modelName = ev.target.value;
    }

    onResModelInput(ev) {
        this.state.resModel = ev.target.value;
    }

    onSelectionFieldInput(ev) {
        this.state.selectionField = ev.target.value;
    }

    onDefaultDateChanged(val) {
        this.state.defaultValue = val || undefined;
    }

    onFieldMatchChange(src, ev) {
        const fname = ev.target.value;
        const found = src.compatibleFields.find((f) => f.name === fname);
        const cur = this.state.fieldMatchings[src.matcherKey][src.dsId] || {};
        this.state.fieldMatchings[src.matcherKey][src.dsId] = {
            chain: fname,
            type: found ? found.type : "",
            offset: cur.offset || 0,
        };
    }

    onOffsetChange(src, ev) {
        const cur = this.state.fieldMatchings[src.matcherKey][src.dsId] || {};
        cur.offset = parseInt(ev.target.value, 10) || 0;
    }

    onSave() {
        const label = (this.state.label || "").trim();
        if (!label) {
            this.state.errorMessage = _t("Please provide a label for this filter.");
            return;
        }
        const filterId = this.isEdit ? this.props.id : buildFilterUuid();
        const filterObj = {
            id: filterId,
            type: this.props.type,
            label,
        };
        if (this.state.defaultValue !== undefined) {
            filterObj.defaultValue = this.state.defaultValue;
        }
        if (this.props.type === "relation") {
            filterObj.modelName = this.state.modelName;
        } else if (this.props.type === "selection") {
            filterObj.resModel = this.state.resModel;
            filterObj.selectionField = this.state.selectionField;
        }

        const cmd = { filter: filterObj };
        for (const [matcherKey, dsMap] of Object.entries(this.state.fieldMatchings)) {
            const cleaned = {};
            for (const [dsId, fm] of Object.entries(dsMap)) {
                if (fm.chain) {
                    cleaned[dsId] = { chain: fm.chain, type: fm.type };
                    if (this.props.type === "date" && fm.offset) {
                        cleaned[dsId].offset = fm.offset;
                    }
                } else {
                    cleaned[dsId] = {};
                }
            }
            cmd[matcherKey] = cleaned;
        }

        const cmdType = this.isEdit ? "EDIT_GLOBAL_FILTER" : "ADD_GLOBAL_FILTER";
        const result = this.env.model.dispatch(cmdType, cmd);
        if (!result.isSuccessful) {
            this.state.errorMessage = _t("Could not save filter. Check that its label is unique and values are valid.");
            return;
        }
        this.env.openSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {});
    }

    onCancel() {
        this.env.openSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {});
    }

    onDelete() {
        if (this.isEdit) {
            this.env.model.dispatch("REMOVE_GLOBAL_FILTER", { id: this.props.id });
        }
        this.env.openSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {});
    }
}

const EDITOR_PANEL_SPECS = [
    ["DATE_FILTER_SIDE_PANEL", _t("Date Filter"), "date"],
    ["RELATION_FILTER_SIDE_PANEL", _t("Relation Filter"), "relation"],
    ["TEXT_FILTER_SIDE_PANEL", _t("Text Filter"), "text"],
    ["BOOLEAN_FILTERS_SIDE_PANEL", _t("Yes/No Filter"), "boolean"],
    ["SELECTION_FILTERS_SIDE_PANEL", _t("Selection Filter"), "selection"],
    ["NUMERIC_FILTERS_SIDE_PANEL", _t("Numeric Filter"), "numeric"],
];

for (const [key, title, filterType] of EDITOR_PANEL_SPECS) {
    sidePanelRegistry.add(key, {
        title,
        Body: GlobalFilterEditorSidePanel,
        computeState: (_getters, props) => ({
            isOpen: true,
            props: { ...(props || {}), type: filterType },
            key: `${key}_${(props && props.id) || "new"}`,
        }),
    });
}
