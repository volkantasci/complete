// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { components, registries } from "@odoo/o-spreadsheet";
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { useService } from "@web/core/utils/hooks";

const { chartDataSourceSidePanelComponentRegistry } = registries;
const { Checkbox, Section } = components;

export class OdooChartConfigSection extends Component {
    static template = "spreadsheet_edition.OdooChartConfigSection";
    static components = { Checkbox, Section };

    props = useProps({
        chartId: t.string(),
        definition: t.object(),
        dataSource: t.object().optional(),
        updateChart: t.function(),
        canUpdateChart: t.function().optional(),
        dataSeriesTitle: t.string().optional(),
        labelRangeTitle: t.string().optional(),
        getLabelRangeOptions: t.function().optional(),
        onErrorMessagesChanged: t.function().optional(),
    });

    setup() {
        this.dialogService = useService("dialog");
        this.fieldService = useService("field");
        this.menuService = useService("menu");
        this.state = proxy({
            modelDisplayName: "",
            modelInvalid: false,
            lastUpdated: new Date().toLocaleTimeString(),
        });

        onWillStart(async () => {
            await this._loadModelInfo();
        });
    }

    get isReadonly() {
        return this.env.model.getters.isReadonly();
    }

    get resModel() {
        return (
            this.props.definition &&
            this.props.definition.dataSource &&
            this.props.definition.dataSource.metaData &&
            this.props.definition.dataSource.metaData.resModel
        );
    }

    get modelLabel() {
        if (!this.resModel) {
            return "";
        }
        return this.state.modelDisplayName
            ? `${this.state.modelDisplayName} (${this.resModel})`
            : this.resModel;
    }

    get domainPreview() {
        const ds = this.props.definition && this.props.definition.dataSource;
        const dom = (ds && ds.searchParams && ds.searchParams.domain) || [];
        return JSON.stringify(dom);
    }

    get relatedFilters() {
        const getters = this.env.model.getters;
        const filters = (getters.getGlobalFilters && getters.getGlobalFilters()) || [];
        const matchMap =
            (getters.getChartFieldMatch && getters.getChartFieldMatch(this.props.chartId)) || {};
        return filters
            .filter((f) => matchMap[f.id] && matchMap[f.id].chain)
            .map((f) => ({ id: f.id, label: f.label }));
    }

    get linkedMenuId() {
        const getters = this.env.model.getters;
        return getters.getChartOdooMenu && getters.getChartOdooMenu(this.props.chartId)
            ? getters.getChartOdooMenu(this.props.chartId).id
            : "";
    }

    get availableMenus() {
        if (!this.menuService || !this.menuService.getAll) {
            return [];
        }
        return this.menuService
            .getAll()
            .filter((m) => m.id && m.name && m.actionID)
            .slice(0, 120);
    }

    async _loadModelInfo() {
        if (!this.resModel) {
            return;
        }
        try {
            const orm = this.env.model.config.custom && this.env.model.config.custom.orm;
            if (orm) {
                const rows = await orm.searchRead(
                    "ir.model",
                    [["model", "=", this.resModel]],
                    ["name"],
                    { limit: 1 }
                );
                this.state.modelDisplayName = rows && rows[0] ? rows[0].name : "";
            }
            await this.fieldService.loadFields(this.resModel);
        } catch {
            this.state.modelInvalid = true;
        }
    }

    onToggleCumulative(val) {
        this.props.updateChart(this.props.chartId, { cumulative: Boolean(val) });
    }

    onToggleStacked(val) {
        this.props.updateChart(this.props.chartId, { stacked: Boolean(val) });
    }

    onEditDomain() {
        if (this.isReadonly || this.state.modelInvalid || !this.resModel) {
            return;
        }
        const ds = this.props.definition.dataSource;
        const currentDomain = new Domain((ds.searchParams && ds.searchParams.domain) || []).toString();
        this.dialogService.add(DomainSelectorDialog, {
            resModel: this.resModel,
            domain: currentDomain,
            isDebugMode: Boolean(window.odoo && window.odoo.debug),
            onConfirm: (nextDomainStr) => {
                const parsed = new Domain(nextDomainStr).toList();
                const nextDs = {
                    ...ds,
                    searchParams: { ...(ds.searchParams || {}), domain: parsed },
                };
                this.props.updateChart(this.props.chartId, { dataSource: nextDs });
                this.state.lastUpdated = new Date().toLocaleTimeString();
            },
        });
    }

    onMenuLinkChange(ev) {
        const raw = ev.target.value;
        const menuId = raw ? parseInt(raw, 10) : undefined;
        this.env.model.dispatch("LINK_ODOO_MENU_TO_CHART", {
            chartId: this.props.chartId,
            odooMenuId: menuId,
        });
    }

    onDeleteChart() {
        const figureId =
            (this.env.model.getters.getFigureIdFromChartId &&
                this.env.model.getters.getFigureIdFromChartId(this.props.chartId)) ||
            this.props.chartId;
        const sheetId =
            (this.env.model.getters.getFigureSheetId &&
                this.env.model.getters.getFigureSheetId(figureId)) ||
            this.env.model.getters.getActiveSheetId();
        this.env.model.dispatch("DELETE_FIGURE", { figureId, sheetId });
    }
}

chartDataSourceSidePanelComponentRegistry.add("odoo", OdooChartConfigSection);
