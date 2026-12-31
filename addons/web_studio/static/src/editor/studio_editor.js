// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps, xml } from "@odoo/owl";
import { useSubEnv } from "@web/owl2/utils";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { session } from "@web/session";
import { View } from "@web/views/view";

import { VIEW_TYPE_META } from "@web_studio/client_action/studio_icons";
import { EditorMenu } from "@web_studio/editor/editor_menu";
import { ViewEditor } from "@web_studio/editor/view_editor";
import { ViewsOverview } from "@web_studio/editor/views_overview";
import { ReportEditor } from "@web_studio/report_editor/report_editor";
import { ReportsKanban } from "@web_studio/report_editor/reports_kanban";
import {
    normalizeActionViews,
    sectionModelFacet,
} from "@web_studio/editor/studio_helpers";

// The embedded section view lives outside the action manager: its control
// panel view-switcher must switch the embedded view instead of calling the
// action service (which has no view controller on the Studio stack).
patch(ControlPanel.prototype, {
    switchView(viewType, newWindow) {
        const handler = this.env.config && this.env.config.oStudioSwitchView;
        if (typeof handler === "function") {
            return handler(viewType, newWindow);
        }
        return super.switchView(viewType, newWindow);
    },
});

/**
 * Embedded standard action inside the Studio main area (item 4): a real Odoo
 * view (control panel with New, search bar with a removable Model facet, view
 * switcher, help, records opening in a form with breadcrumbs) rendered under
 * the Studio editor menu instead of the old custom card/popup.
 */
export class StudioSectionView extends Component {
    static template = xml`
        <div class="o_studio_section_view h-100 w-100 overflow-auto">
            <View t-key="this.viewKey" t-props="this.viewProps"/>
        </div>
    `;
    static components = { View };

    props = useProps({
        action: t.object(),
        modelName: t.string().optional(),
        modelId: t.any().optional(),
        onBackToStudio: t.function().optional(),
    });

    setup() {
        this.action = useService("action");
        this.state = proxy({ viewType: null, formResId: false, nonce: 0 });
        const action = this.props.action || {};
        const views = action.views || [[false, "list"], [false, "form"]];
        const multiView = views.find((v) => v[1] !== "form" && v[1] !== "search");
        this.initialViewType = multiView ? multiView[1] : "form";
        this.state.viewType = this.initialViewType;
        this.views = views;

        this.crumbs = [
            {
                jsId: "studio_section",
                name: action.name || "Automations",
                isFormView: false,
                url: "#",
                onSelected: () => {
                    if (this.props.onBackToStudio) {
                        this.props.onBackToStudio();
                    }
                },
            },
            {
                jsId: "studio_section_list",
                name: action.name || "Automations",
                isFormView: false,
                url: "#",
                onSelected: () => {
                    this.state.formResId = false;
                    this.state.viewType = this.initialViewType;
                },
            },
        ];
        this._installEnv();
    }

    _installEnv() {
        const parentEnv = this.env;
        const self = this;
        const config = {
            ...(parentEnv.config || {}),
            actionId: false,
            actionType: "ir.actions.act_window",
            actionName: this.props.action.name || "",
            get viewType() {
                return self.state.viewType;
            },
            get views() {
                return self.views;
            },
            get viewSwitcherEntries() {
                return self.viewSwitcherEntries;
            },
            get breadcrumbs() {
                return self.state.viewType === "form" ? self.formBreadcrumbs : self.breadcrumbs;
            },
            oStudioSwitchView: (viewType) => self._switchViewType(viewType),
            noBreadcrumbs: false,
            isReloadingController: false,
            getDisplayName: () => (self.props.action && self.props.action.name) || "",
            setDisplayName: () => {},
            historyBack: () => {},
            onLoadError: () => {},
            pagerProps: {},
        };
        useSubEnv({ config });
    }

    get viewSwitcherEntries() {
        return this.views
            .filter((v) => v[1] !== "form" && v[1] !== "search")
            .map((v) => ({
                type: v[1],
                name: this._viewName(v[1]),
                icon: this._viewIcon(v[1]),
                multiRecord: true,
                active: v[1] === this.state.viewType,
                onSelected: () => this._switchViewType(v[1]),
            }));
    }

    get breadcrumbs() {
        return this.crumbs;
    }

    async _switchViewType(viewType) {
        if (viewType === this.state.viewType && !this.state.formResId) {
            return;
        }
        this.state.formResId = false;
        this.state.viewType = viewType;
    }

    async onSelectRecord(resId) {
        this.state.formResId = resId || false;
        this.state.viewType = "form";
    }

    onCreateRecord() {
        return this.onSelectRecord(false);
    }

    async onSaveRecord(record) {
        if (record && record.resId) {
            this.state.formResId = record.resId;
        }
    }

    onDiscardRecord() {
        if (this.props.onBackToStudio) {
            // stay in the section list when discarding a new record
            this.state.formResId = false;
            this.state.viewType = this.initialViewType;
        }
    }

    get formBreadcrumbs() {
        if (this.state.viewType !== "form") {
            return this.crumbs;
        }
        return [
            this.crumbs[0],
            {
                jsId: "studio_section_list",
                name: this.props.action.name || "Automations",
                isFormView: false,
                url: "#",
                onSelected: () => {
                    this.state.formResId = false;
                    this.state.viewType = this.initialViewType;
                },
            },
            {
                jsId: "studio_section_form",
                name: this.state.formResId ? `#${this.state.formResId}` : "New",
                isFormView: true,
                url: "#",
                onSelected: () => {},
            },
        ];
    }

    get displayName() {
        return this.props.action.name || "";
    }

    _viewName(viewType) {
        const info = (session && session.view_info) || {};
        return (info[viewType] && info[viewType].display_name) || viewType;
    }

    _viewIcon(viewType) {
        const info = (session && session.view_info) || {};
        return (info[viewType] && info[viewType].icon) || "view_list";
    }

    get viewProps() {
        const action = this.props.action || {};
        const views = [...normalizeActionViews(action).views];
        if (!views.some((v) => v[1] === "search")) {
            const searchViewId = Array.isArray(action.search_view_id)
                ? action.search_view_id[0]
                : action.search_view_id || false;
            views.push([searchViewId, "search"]);
        }
        const resModel = action.res_model;
        const context = { ...(action.context || {}) };
        // Model facet: a removable pre-filter created as a default dynamic
        // filter; the model domain term is dropped from the action domain so
        // removing the facet really widens the section (item 4).
        const facet = sectionModelFacet(resModel, this.props.modelName, this.props.modelId);
        const dynamicFilters = [];
        if (facet) {
            dynamicFilters.push({
                description: facet.label,
                domain: [[facet.field, "=", facet.value]],
                is_default: true,
            });
        }
        const domain = Array.isArray(action.domain)
            ? action.domain.filter(
                  (term) =>
                      !(
                          Array.isArray(term) &&
                          facet &&
                          facet.domainFields.includes(term[0]) &&
                          term[1] === "="
                      )
              )
            : [];
        const viewType = this.state.viewType;
        const props = {
            resModel,
            type: viewType,
            views,
            context,
            domain,
            dynamicFilters,
            searchViewId: views.find((v) => v[1] === "search")[0],
            display: { controlPanel: {} },
            noBreadcrumbs: false,
            loadActionMenus: false,
            loadIrFilters: true,
            noContentHelp: action.help || undefined,
            className: "o_studio_section_action",
            createRecord: () => this.onCreateRecord(),
            selectRecord: (resId) => this.onSelectRecord(resId),
        };
        // Records open in the embedded form with a visible Studio section trail.
        if (viewType === "form") {
            props.resId = this.state.formResId || false;
            props.onSave = (record) => this.onSaveRecord(record);
            props.onDiscard = () => this.onDiscardRecord();
        }
        return props;
    }

    /** Force a fresh View/controller mount on view type or form record changes. */
    get viewKey() {
        return `${this.state.viewType}:${this.state.formResId || "new"}`;
    }
}

export class StudioEditor extends Component {
    static template = "web_studio.StudioEditor";
    static components = {
        EditorMenu,
        ReportEditor,
        ReportsKanban,
        StudioSectionView,
        ViewEditor,
        ViewsOverview,
    };

    setup() {
        this.studio = useService("studio");
        this.action = useService("action");
        this.orm = useService("orm");
        this.historyApi = null;

        this.state = proxy({
            activeTab: this.studio.editorTab || "views",
            activeViewType: this.studio.editedViewType || null,
            activeReport: this.studio.editedReport || null,
            recordCount: 1,
            modelMeta: { model: "res.partner", transient: false, is_abstract: false, is_concrete: true },
            canUndo: false,
            canRedo: false,
            saveStatus: "",
            sectionAction: null,
            sectionActionName: "",
            sectionModelId: false,
            rev: 0,
        });

        onWillStart(async () => {
            await this._refreshModelCount();
        });

        useBus(this.env.bus, "STUDIO:ACTION-RELOADED", async () => {
            this.state.rev += 1;
            await this._refreshModelCount();
        });
    }

    get editedAction() {
        void this.state.rev;
        return this.studio.editedAction || { res_model: "res.partner", view_mode: "list,form" };
    }

    get resModel() {
        return this.editedAction.res_model || "res.partner";
    }

    get viewModes() {
        const raw = this.editedAction.view_mode || "list,form";
        return raw
            .split(",")
            .map((m) => m.trim())
            .filter(Boolean);
    }

    get subBreadcrumbLabel() {
        if (this.state.activeTab === "views" && this.state.activeViewType) {
            const meta = VIEW_TYPE_META[this.state.activeViewType];
            return meta ? meta.label : this.state.activeViewType;
        }
        if (this.state.activeTab === "reports" && this.state.activeReport) {
            return this.state.activeReport.name || "Report";
        }
        return "";
    }

    async _refreshModelCount() {
        let info = {};
        try {
            const rows = await this.orm.searchRead(
                "ir.model",
                [["model", "=", this.resModel]],
                ["model", "transient"],
                { limit: 1 }
            );
            info = rows[0] || {};
        } catch {
            info = {};
        }
        const meta = {
            model: this.resModel,
            transient: Boolean(info.transient),
            is_abstract: false,
            is_auto: true,
            is_concrete: !info.transient,
        };
        for (const tab of registry.category("web_studio.editor_tabs").getAll()) {
            if (typeof tab.enrichModelMeta === "function") {
                try {
                    Object.assign(meta, (await tab.enrichModelMeta(this.env, this.resModel)) || {});
                } catch {
                    // keep default metadata
                }
            }
        }
        this.state.modelMeta = meta;
        try {
            this.state.recordCount = await this.orm.searchCount(this.resModel, []);
        } catch {
            this.state.recordCount = 1;
        }
    }

    registerHistoryApi(api) {
        this.historyApi = api;
    }

    onHistoryChange({ canUndo, canRedo }) {
        this.state.canUndo = canUndo;
        this.state.canRedo = canRedo;
    }

    onSaveStatus(status) {
        this.state.saveStatus = status;
    }

    onUndo() {
        if (this.historyApi) {
            this.historyApi.undo();
        }
    }

    onRedo() {
        if (this.historyApi) {
            this.historyApi.redo();
        }
    }

    onClickRootBreadcrumb() {
        if (this.state.activeTab === "views") {
            this.state.activeViewType = null;
            this.studio.editedViewType = null;
        } else if (this.state.activeTab === "reports") {
            this.state.activeReport = null;
            this.studio.editedReport = null;
        }
    }

    async onSelectTab(tabId) {
        this.state.activeTab = tabId;
        this.studio.editorTab = tabId;
        if (tabId === "views") {
            this.state.activeReport = null;
            return;
        }
        if (tabId === "reports") {
            this.state.activeReport = null;
            return;
        }
        const tabDef = registry.category("web_studio.editor_tabs").get(tabId, null);
        if (tabDef && typeof tabDef.action === "function") {
            const customAct = await tabDef.action(this.env, {
                resModel: this.resModel,
                modelMeta: this.state.modelMeta,
                action: this.action,
                orm: this.orm,
            });
            if (customAct) {
                this.state.sectionAction = normalizeActionViews(customAct);
                this.state.sectionActionName = customAct.name || tabDef.label || tabId;
                await this.action.doAction(customAct);
            }
            return;
        }
        const act = await rpc("/web_studio/get_studio_action", {
            action_name: tabId,
            model: this.resModel,
        });
        this.state.sectionAction = normalizeActionViews(act);
        this.state.sectionActionName = (act && act.name) || tabId;
        this.state.sectionModelId = false;
        try {
            const modelRows = await this.orm.searchRead(
                "ir.model",
                [["model", "=", this.resModel]],
                ["id"],
                { limit: 1 }
            );
            this.state.sectionModelId = (modelRows[0] && modelRows[0].id) || false;
        } catch {
            this.state.sectionModelId = false;
        }
    }

    onSelectViewType(viewType) {
        this.state.activeTab = "views";
        this.state.activeViewType = viewType;
        this.studio.editorTab = "views";
        this.studio.editedViewType = viewType;
    }

    async onActionChanged() {
        await this.studio.reloadEditedAction();
        this.state.rev += 1;
    }

    onOpenReport(report) {
        this.state.activeReport = report;
        this.studio.editedReport = report;
    }

    onBackToReports() {
        this.state.activeReport = null;
        this.studio.editedReport = null;
    }

    /** Item 4: section tabs keep the standard action inside the Studio main area. */
    onBackToStudioSection() {
        this.state.sectionAction = null;
        this.state.sectionActionName = "";
    }
}
