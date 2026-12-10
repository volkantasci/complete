// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";

import { VIEW_TYPE_META } from "@web_studio/client_action/studio_icons";
import { EditorMenu } from "@web_studio/editor/editor_menu";
import { ViewEditor } from "@web_studio/editor/view_editor";
import { ViewsOverview } from "@web_studio/editor/views_overview";
import { ReportEditor } from "@web_studio/report_editor/report_editor";
import { ReportsKanban } from "@web_studio/report_editor/reports_kanban";

export class StudioEditor extends Component {
    static template = "web_studio.StudioEditor";
    static components = {
        EditorMenu,
        ReportEditor,
        ReportsKanban,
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
            sectionRows: [],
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
                this.state.sectionAction = customAct;
                this.state.sectionActionName = customAct.name || tabDef.label || tabId;
                await this.action.doAction(customAct);
            }
            return;
        }
        const act = await rpc("/web_studio/get_studio_action", {
            action_name: tabId,
            model: this.resModel,
        });
        this.state.sectionAction = act;
        this.state.sectionActionName = (act && act.name) || tabId;
        if (act && act.res_model) {
            this.state.sectionRows = await this.orm.searchRead(
                act.res_model,
                act.domain || [],
                ["id", "display_name"],
                { limit: 50, context: act.context || {} }
            );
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

    async onOpenSectionInMainApp() {
        if (this.state.sectionAction) {
            await this.action.doAction({ ...this.state.sectionAction, target: "new" });
        }
    }

    async onOpenSectionRecord(recId) {
        if (!this.state.sectionAction) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: this.state.sectionAction.res_model,
            res_id: recId,
            views: [[false, "form"]],
            target: "new",
        });
    }
}
