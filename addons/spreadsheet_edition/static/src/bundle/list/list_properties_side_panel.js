// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const Checkbox = oSpreadsheet.components.Checkbox;
const Section = oSpreadsheet.components.Section;

export class OdooListPropertiesSidePanel extends Component {
    static template = "spreadsheet_edition.OdooListPropertiesSidePanel";
    static components = { Checkbox, Dropdown, DropdownItem, Section };

    props = useProps({
        listId: t.string(),
        onCloseSidePanel: t.function().optional(),
    });

    setup() {
        this.dialogService = useService("dialog");
        this.fieldService = useService("field");
        this.state = proxy({
            modelDisplayName: "",
            modelInvalid: false,
            availableFields: [],
            fieldToAdd: "",
            calcName: "",
            calcFormula: "",
            addingCalc: false,
            fetchedCount: 20,
            lastUpdated: new Date().toLocaleTimeString(),
        });

        onWillStart(async () => {
            await this._loadListMeta(this.props.listId);
        });
        onWillUpdateProps(async (nextProps) => {
            if (nextProps.listId !== this.props.listId) {
                await this._loadListMeta(nextProps.listId);
            }
        });
    }

    get definition() {
        return this.env.model.getters.getListDefinition(this.props.listId);
    }

    get normalizedColumns() {
        return ((this.definition && this.definition.columns) || []).map((col) =>
            typeof col === "string" ? { name: col, string: col } : col
        );
    }

    get isReadonly() {
        return Boolean(this.env.model.getters.isReadonly());
    }

    toggleAddingCalc() {
        this.state.addingCalc = !this.state.addingCalc;
    }

    get modelLabel() {
        const tech = this.definition && this.definition.model;
        if (!tech) {
            return "";
        }
        return this.state.modelDisplayName ? `${this.state.modelDisplayName} (${tech})` : tech;
    }

    get domainPreview() {
        return JSON.stringify((this.definition && this.definition.domain) || []);
    }

    get relatedFilters() {
        const getters = this.env.model.getters;
        const filters = (getters.getGlobalFilters && getters.getGlobalFilters()) || [];
        const matchMap =
            (getters.getListFieldMatch && getters.getListFieldMatch(this.props.listId)) || {};
        return filters
            .filter((f) => matchMap[f.id] && matchMap[f.id].chain)
            .map((f) => ({ id: f.id, label: f.label }));
    }

    async _loadListMeta(listId) {
        const def = this.env.model.getters.getListDefinition(listId);
        if (!def || !def.model) {
            return;
        }
        this.state.modelInvalid = false;
        try {
            const orm = this.env.model.config.custom && this.env.model.config.custom.orm;
            if (orm) {
                const rows = await orm.searchRead("ir.model", [["model", "=", def.model]], ["name"], {
                    limit: 1,
                });
                this.state.modelDisplayName = rows && rows[0] ? rows[0].name : "";
            }
            const fields = await this.fieldService.loadFields(def.model);
            this.state.availableFields = Object.entries(fields || {})
                .filter(([, fdef]) => fdef.type !== "binary")
                .map(([name, fdef]) => ({
                    name,
                    string: fdef.string || name,
                    type: fdef.type,
                }))
                .sort((a, b) => a.string.localeCompare(b.string));
        } catch {
            this.state.modelInvalid = true;
        }
    }

    _updateDef(patchObj) {
        const next = { ...this.definition, ...patchObj };
        this.env.model.dispatch("UPDATE_ODOO_LIST", { listId: this.props.listId, list: next });
        this.state.lastUpdated = new Date().toLocaleTimeString();
    }

    onRename(ev) {
        const val = ev.target.value.trim();
        if (val && val !== this.definition.name) {
            this.env.model.dispatch("RENAME_ODOO_LIST", {
                listId: this.props.listId,
                name: val,
            });
        }
    }

    onFieldToAddChange(ev) {
        this.state.fieldToAdd = ev.target.value;
    }

    onCalcNameInput(ev) {
        this.state.calcName = ev.target.value;
    }

    onCalcFormulaInput(ev) {
        this.state.calcFormula = ev.target.value;
    }

    onAddColumn() {
        if (!this.state.fieldToAdd) {
            return;
        }
        const f = this.state.availableFields.find((x) => x.name === this.state.fieldToAdd);
        if (!f) {
            return;
        }
        const cols = [...(this.definition.columns || []), { name: f.name, type: f.type }];
        this._updateDef({ columns: cols });
        this.state.fieldToAdd = "";
    }

    onAddCalculatedColumn() {
        const name = (this.state.calcName || "").trim();
        const formula = (this.state.calcFormula || "").trim();
        if (!name || !formula) {
            return;
        }
        const sheetId = this.env.model.getters.getActiveSheetId();
        const cols = [
            ...(this.definition.columns || []),
            {
                name,
                string: name,
                type: "char",
                computedBy: { formula: formula.startsWith("=") ? formula : `=${formula}`, sheetId },
            },
        ];
        this._updateDef({ columns: cols });
        this.state.calcName = "";
        this.state.calcFormula = "";
        this.state.addingCalc = false;
    }

    onToggleHideColumn(idx) {
        const cols = this.normalizedColumns.map((c, i) =>
            i === idx ? { ...c, hidden: !c.hidden } : c
        );
        this._updateDef({ columns: cols });
    }

    onRemoveColumn(idx) {
        const cols = this.normalizedColumns.filter((_, i) => i !== idx);
        if (cols.length) {
            this._updateDef({ columns: cols });
        }
    }

    onToggleTranslateHeaders(val) {
        this._updateDef({ translateHeaders: Boolean(val) });
    }

    onFetchMoreRecords() {
        this.state.fetchedCount += 20;
        const ds =
            this.env.model.getters.getListDataSource &&
            this.env.model.getters.getListDataSource(this.props.listId);
        if (ds && ds.increaseMaxPosition) {
            ds.increaseMaxPosition(this.state.fetchedCount);
            ds.load({ reload: true });
        }
    }

    onSortChange(ev) {
        const fieldName = ev.target.value;
        const orderBy = fieldName ? [{ name: fieldName, asc: true }] : [];
        this._updateDef({ orderBy });
    }

    onEditDomain() {
        if (this.isReadonly || this.state.modelInvalid) {
            return;
        }
        const currentDomain = new Domain(this.definition.domain || []).toString();
        this.dialogService.add(DomainSelectorDialog, {
            resModel: this.definition.model,
            domain: currentDomain,
            isDebugMode: Boolean(window.odoo && window.odoo.debug),
            onConfirm: (nextDomainStr) => {
                const parsed = new Domain(nextDomainStr).toList();
                this.env.model.dispatch("UPDATE_ODOO_LIST_DOMAIN", {
                    listId: this.props.listId,
                    domain: parsed,
                });
                this.state.lastUpdated = new Date().toLocaleTimeString();
            },
        });
    }

    onReinsert(mode) {
        const cursor = this.env.model.getters.getActivePosition();
        const cols = this.definition.columns;
        this.env.model.dispatch("RE_INSERT_ODOO_LIST", {
            listId: this.props.listId,
            sheetId: cursor.sheetId,
            col: cursor.col,
            row: cursor.row,
            linesNumber: this.state.fetchedCount,
            columns: cols,
            mode,
        });
    }

    onDuplicate() {
        const freshId = this.env.model.getters.getNextListId();
        this.env.model.dispatch("DUPLICATE_ODOO_LIST", {
            listId: this.props.listId,
            newListId: freshId,
        });
        this.env.openSidePanel("LIST_PROPERTIES_PANEL", { listId: freshId });
    }

    onDeleteList() {
        const closeCb = this.props.onCloseSidePanel;
        this.env.model.dispatch("REMOVE_ODOO_LIST", { listId: this.props.listId });
        if (closeCb) {
            closeCb();
        }
    }
}

oSpreadsheet.registries.sidePanelRegistry.add("LIST_PROPERTIES_PANEL", {
    title(_env, props) {
        const num = (props && props.listId) || "";
        return _t("List #%s", num);
    },
    Body: OdooListPropertiesSidePanel,
    computeState(getters, props) {
        if (!props || !props.listId || !getters.isExistingList(props.listId)) {
            return { isOpen: false };
        }
        return {
            isOpen: true,
            props,
            key: `LIST_PROPERTIES_PANEL_${props.listId}`,
        };
    },
});
