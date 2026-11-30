// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { useService } from "@web/core/utils/hooks";

const { PivotDeferUpdate, PivotLayoutConfigurator, PivotTitleSection, Section, ValidationMessages } =
    oSpreadsheet.components;

export class OdooPivotConfigPanel extends Component {
    static template = "spreadsheet_edition.OdooPivotSidePanel";
    static components = {
        PivotDeferUpdate,
        PivotLayoutConfigurator,
        PivotTitleSection,
        Section,
        ValidationMessages,
    };

    props = useProps({
        pivotId: t.string(),
        onCloseSidePanel: t.function(),
    });

    scrollContainerRef = signal.ref();

    setup() {
        this.dialogs = useService("dialog");
        this.fieldsSvc = useService("field");
        this.pivotStore = oSpreadsheet.stores.useLocalStore(
            oSpreadsheet.stores.PivotSidePanelStore,
            this.props.pivotId
        );
        this.panelState = proxy({
            modelCaption: "",
            invalidModel: false,
            refreshedAt: new Date().toLocaleTimeString(),
        });

        onWillStart(async () => {
            await this._fetchModelMetadata();
        });
    }

    get runtimeDef() {
        return this.pivotStore.definition;
    }

    get lockedSheet() {
        return Boolean(this.env.model.getters.isReadonly());
    }

    get modelTitle() {
        const modelKey = this.runtimeDef && this.runtimeDef.model;
        if (!modelKey) {
            return "";
        }
        return this.panelState.modelCaption
            ? `${this.panelState.modelCaption} (${modelKey})`
            : modelKey;
    }

    get domainSummary() {
        const rawDom = (this.runtimeDef && this.runtimeDef.domain) || [];
        return JSON.stringify(rawDom);
    }

    get matchedFilters() {
        const getters = this.env.model.getters;
        const allFilters = (getters.getGlobalFilters && getters.getGlobalFilters()) || [];
        const matchObj =
            (getters.getPivotFieldMatch && getters.getPivotFieldMatch(this.props.pivotId)) || {};
        return allFilters
            .filter((flt) => matchObj[flt.id] && matchObj[flt.id].chain)
            .map((flt) => ({ id: flt.id, label: flt.label, chain: matchObj[flt.id].chain }));
    }

    get unreferencedPivot() {
        const getters = this.env.model.getters;
        return Boolean(getters.isPivotUnused && getters.isPivotUnused(this.props.pivotId));
    }

    async _fetchModelMetadata() {
        const modelKey = this.runtimeDef && this.runtimeDef.model;
        if (!modelKey) {
            return;
        }
        try {
            const customCfg = this.env.model.config.custom;
            const ormSvc = customCfg && customCfg.orm;
            if (ormSvc) {
                const found = await ormSvc.searchRead(
                    "ir.model",
                    [["model", "=", modelKey]],
                    ["name"],
                    { limit: 1 }
                );
                if (found && found[0]) {
                    this.panelState.modelCaption = found[0].name;
                }
            }
            await this.fieldsSvc.loadFields(modelKey);
        } catch {
            this.panelState.invalidModel = true;
        }
    }

    resolveScrollContainer() {
        return this.scrollContainerRef();
    }

    swapPivotAxes() {
        const { rows, columns } = this.runtimeDef;
        this.handleDimensionChange({ rows: columns, columns: rows });
    }

    handleDimensionChange(patchDef) {
        this.pivotStore.update(patchDef);
        this.panelState.refreshedAt = new Date().toLocaleTimeString();
    }

    handleFilterChange(patchDef) {
        this.pivotStore.update(patchDef);
    }

    openDomainModal() {
        if (this.lockedSheet || this.panelState.invalidModel) {
            return;
        }
        const serialized = new Domain(this.runtimeDef.domain || []).toString();
        this.dialogs.add(DomainSelectorDialog, {
            resModel: this.runtimeDef.model,
            domain: serialized,
            isDebugMode: Boolean(window.odoo && window.odoo.debug),
            onConfirm: (nextDomainStr) => {
                const domainList = new Domain(nextDomainStr).toList();
                this.pivotStore.update({ domain: domainList });
                this.pivotStore.applyUpdate();
                this.panelState.refreshedAt = new Date().toLocaleTimeString();
            },
        });
    }

    openGlobalFilters() {
        this.env.openSidePanel("GLOBAL_FILTERS_SIDE_PANEL", {});
    }

    removePivot() {
        this.env.model.dispatch("REMOVE_PIVOT", { pivotId: this.props.pivotId });
        this.props.onCloseSidePanel();
    }
}

oSpreadsheet.registries.pivotSidePanelRegistry.add("ODOO", { editor: OdooPivotConfigPanel });
