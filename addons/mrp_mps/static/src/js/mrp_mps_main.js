// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    Component,
    onWillStart,
    onWillUpdateProps,
    proxy,
    signal,
    t,
    useProps,
} from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";  // mps-clean
import { registry } from "@web/core/registry";  // mps-clean
import { download } from "@web/core/network/download";  // mps-clean
import { useBus, useService } from "@web/core/utils/hooks";  // mps-clean
import { _t } from "@web/core/l10n/translation";  // mps-clean
import { WithSearch } from "@web/search/with_search/with_search";  // mps-clean
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";  // mps-clean
import { MrpMpsControlPanel } from "./mrp_mps_control_panel";  // mps-clean
import { MpsLineComponent } from "./mrp_mps_line";  // mps-clean
import { MasterProductionScheduleModel } from "./mrp_mps_model";  // mps-clean
import { MrpMpsSearchModel } from "./mrp_mps_search_model";  // mps-clean
import "./mrp_mps_import_menu";  // mps-clean
import "./mrp_mps_selection";  // mps-clean

/** Grid body of the Master Production Schedule workspace. */
export class MainComponent extends Component {  // mps-clean
    static template = "mrp_mps.MainComponent";  // mps-clean
    static components = { MrpMpsControlPanel, MpsLineComponent };  // mps-clean
    props = useProps({
        action: t.object().optional(),  // mps-clean
        actionId: t.any().optional(),  // mps-clean
        className: t.string().optional(),  // mps-clean
        globalState: t.object().optional(),  // mps-clean
        updateActionState: t.function().optional(),  // mps-clean
        display: t.object().optional(),  // mps-clean
        context: t.object().optional(),  // mps-clean
        domain: t.array().optional(),  // mps-clean
        groupBy: t.array().optional(),  // mps-clean
        orderBy: t.array().optional(),  // mps-clean
        searchModel: t.object().optional(),  // mps-clean
    });

    setup() {
        this.orm = useService("orm");  // mps-clean
        this.actionService = useService("action");  // mps-clean
        this.dialogService = useService("dialog");  // mps-clean
        this.notificationService = useService("notification");  // mps-clean
        this.ui = useService("ui");  // mps-clean
        this.rootRef = signal.ref();  // mps-clean
        this.model = new MasterProductionScheduleModel(this.env, {  // mps-clean
            domain: this.props.domain || [],  // mps-clean
            context: this.props.context || {},  // mps-clean
        });
        this.loadedDomain = JSON.stringify(this.props.domain || []);  // mps-clean
        onWillUpdateProps(async (nextProps) => {  // mps-clean
            await this.reloadForDomain(nextProps.domain);  // mps-clean
        });
        if (this.env.searchModel) {  // mps-clean
            useBus(this.env.searchModel, "update", async () => {  // mps-clean
                const currentDomain =
                    this.env.searchModel?.domain || this.props.domain || [];  // mps-clean
                await this.reloadForDomain(currentDomain);  // mps-clean
            });
        }
        onWillStart(async () => {
            await this.model.load();
        });
    }

    async reloadForDomain(domain) {  // mps-clean
        const nextDomain = Array.isArray(domain) ? domain : [];  // mps-clean
        const key = JSON.stringify(nextDomain);  // mps-clean
        if (key === this.loadedDomain) {  // mps-clean
            return;
        }
        this.loadedDomain = key;
        await this.model.load(nextDomain);  // mps-clean
    }

    get revision() {
        return this.model.rev();
    }

    get schedules() {
        return this.model.orderedSchedules;  // mps-clean
    }

    get dates() {
        return this.model.dates;
    }

    get groups() {
        return this.model.groups;
    }

    get periodScale() {
        return this.model.currentScale;  // mps-clean
    }

    get periodChoices() {
        return this.model.periodChoices;  // mps-clean
    }

    get editable() {
        return this.periodScale === this.model.manufacturingPeriod;  // mps-clean
    }

    get pagination() {
        const start = this.model.count ? this.model.offset + 1 : 0;  // mps-clean
        const end = Math.min(
            this.model.offset + this.schedules.length,  // mps-clean
            this.model.count
        );
        return {
            offset: this.model.offset,  // mps-clean
            limit: this.model.limit,
            total: this.model.count,
            start,
            end,
        };
    }

    get selectionCount() {
        return this.model.selectedIds.size;  // mps-clean
    }

    get allSelected() {
        return (
            this.schedules.length > 0 &&  // mps-clean
            this.schedules.every((schedule) =>  // mps-clean
                this.model.selectedIds.has(schedule.id)  // mps-clean
            )
        );
    }

    isSelected(scheduleId) {
        return this.model.selectedIds.has(scheduleId);  // mps-clean
    }

    onToggleSelectAll(ev) {
        this.model.selectAll(ev.target.checked);  // mps-clean
    }

    onToggleSelect(scheduleId, selected) {  // mps-clean
        this.model.toggleSelection(scheduleId, selected);  // mps-clean
    }

    async onScaleChange(scale) {  // mps-clean
        await this.model.setScale(scale);  // mps-clean
    }

    async onToggleGroup(key, value) {  // mps-clean
        await this.model.toggleGroup(key, value);  // mps-clean
    }

    _notifyError(error) {
        this.notificationService.add(String(error.message || error), {  // mps-clean
            type: "danger",
        });
    }

    async onEditForecast(scheduleId, dateIndex, value) {  // mps-clean
        try {
            await this.model.setForecastQty(scheduleId, dateIndex, value);  // mps-clean
        } catch (error) {
            this._notifyError(error);
        }
    }

    async onEditReplenish(scheduleId, dateIndex, value) {  // mps-clean
        try {
            await this.model.setReplenishQty(scheduleId, dateIndex, value);  // mps-clean
        } catch (error) {
            this._notifyError(error);
        }
    }

    async onResetReplenish(scheduleId, dateIndex) {  // mps-clean
        await this.model.resetReplenishQty(scheduleId, dateIndex);  // mps-clean
    }

    async onOrderAll() {
        const ids = this.schedules  // mps-clean
            .filter((schedule) => schedule.replenish_trigger !== "never")  // mps-clean
            .map((schedule) => schedule.id);  // mps-clean
        if (ids.length) {
            await this.model.orderSchedules(ids, null);  // mps-clean
        }
    }

    async onOrderRow(scheduleId) {  // mps-clean
        if (this.editable) {
            await this.model.orderSchedules([scheduleId], 1);  // mps-clean
        }
    }

    _reloadOnClose() {
        return {
            onClose: async () => {
                await this.model.load();
            },
        };
    }

    async onSuggestForecast(scheduleId) {  // mps-clean
        const action = await this.model.updateForecasts([scheduleId]);  // mps-clean
        if (action) {
            await this.actionService.doAction(action, this._reloadOnClose());  // mps-clean
        }
    }

    async onAddProduct() {
        await this.actionService.doAction(  // mps-clean
            "mrp_mps.action_mrp_mps_form_view",  // mps-clean
            this._reloadOnClose()
        );
    }

    async onOpenScheduleForm(scheduleId) {  // mps-clean
        const action = {
            type: "ir.actions.act_window",  // mps-clean
            res_model: "mrp.production.schedule",  // mps-clean
            res_id: scheduleId,
            views: [[false, "form"]],
            view_mode: "form",
            target: "new",
        };
        await this.actionService.doAction(action, this._reloadOnClose());  // mps-clean
    }

    async onOpenActualDemand(scheduleId, row) {  // mps-clean
        const action = await this.orm.call(  // mps-clean
            "mrp.production.schedule",  // mps-clean
            "action_open_actual_demand_details",  // mps-clean
            [[scheduleId], row.period_label, row.date_start, row.date_stop],  // mps-clean
            { context: this.props.context || {} }  // mps-clean
        );
        if (action) {
            await this.actionService.doAction(action);  // mps-clean
        }
    }

    async onOpenReplenish(scheduleId, row) {  // mps-clean
        const action = await this.orm.call(  // mps-clean
            "mrp.production.schedule",  // mps-clean
            "action_open_actual_replenishment_details",  // mps-clean
            [[scheduleId], row.period_label, row.date_start, row.date_stop],  // mps-clean
            { context: this.props.context || {} }  // mps-clean
        );
        if (action) {
            await this.actionService.doAction(action);  // mps-clean
        }
    }

    async onSelectionAction(key) {  // mps-clean
        const ids = [...this.model.selectedIds];  // mps-clean
        if (!ids.length) {
            return;
        }
        if (key === "delete") {
            this.dialogService.add(ConfirmationDialog, {  // mps-clean
                title: _t("Delete schedules"),  // mps-clean
                body: _t("Delete the selected production schedules?"),  // mps-clean
                confirmLabel: _t("Delete"),  // mps-clean
                cancelLabel: _t("Discard"),  // mps-clean
                confirm: async () => {
                    await this.model.unlinkSchedules(ids);  // mps-clean
                },
            });
        } else if (key === "order") {  // mps-clean
            await this.model.orderSchedules(ids, null);  // mps-clean
        } else if (key === "update") {  // mps-clean
            const action = await this.model.updateForecasts(ids);  // mps-clean
            if (action) {
                await this.actionService.doAction(  // mps-clean
                    action,
                    this._reloadOnClose()
                );
            }
        } else if (key === "export") {  // mps-clean
            await this.exportSelected(ids);  // mps-clean
        }
    }

    async exportSelected(ids) {  // mps-clean
        await download({
            url: "/web/export/xlsx",
            data: {
                data: JSON.stringify({
                    model: "mrp.production.schedule",  // mps-clean
                    import_compat: false,
                    context: this.props.context || {},  // mps-clean
                    domain: [["id", "in", ids]],  // mps-clean
                    fields: [
                        { name: "product_id", label: _t("Product") },  // mps-clean
                        { name: "warehouse_id", label: _t("Warehouse") },  // mps-clean
                        {
                            name: "forecast_target_qty",  // mps-clean
                            label: _t("Safety Stock Target"),  // mps-clean
                        },
                        {
                            name: "min_to_replenish_qty",  // mps-clean
                            label: _t("Minimum to Replenish"),  // mps-clean
                        },
                        {
                            name: "replenish_trigger",  // mps-clean
                            label: _t("Replenishment Trigger"),  // mps-clean
                        },
                    ],
                    groupby: [],
                    ids: false,
                }),
            },
        });
    }

    async onPagerChange(direction) {  // mps-clean
        await this.model.changePage(direction);  // mps-clean
    }
}

/** Top-level client action wrapping the search model and the workspace. */
export class MainComponentAction extends Component {  // mps-clean
    static template = "mrp_mps.MainComponentAction";  // mps-clean
    static components = { WithSearch, MainComponent };  // mps-clean
    props = useProps(standardActionServiceProps);  // mps-clean

    setup() {
        if (this.env.config) {
            this.env.config.mpsImportRecords = true;  // mps-clean
        }
        this.actionService = useService("action");  // mps-clean
        this.viewService = useService("view");  // mps-clean
        this.state = proxy({
            ready: false,
            searchViewArch: "<search/>",  // mps-clean
            searchViewFields: {},
            error: null,
        });
        onWillStart(() => this.loadSearchView());  // mps-clean
    }

    async loadSearchView() {
        try {
            const result = await this.viewService.loadViews(  // mps-clean
                {
                    resModel: "mrp.production.schedule",  // mps-clean
                    views: [[false, "search"]],  // mps-clean
                    context: this.props.action?.context || {},  // mps-clean
                },
                { actionId: this.props.actionId, loadIrFilters: true }  // mps-clean
            );
            this.state.searchViewArch = result.views.search.arch;  // mps-clean
            this.state.searchViewFields = result.fields;  // mps-clean
        } catch (error) {
            this.state.error = String(  // mps-clean
                error && error.message ? error.message : error  // mps-clean
            );
        } finally {
            this.state.ready = true;
        }
    }

    get withSearchProps() {
        return {
            resModel: "mrp.production.schedule",  // mps-clean
            SearchModel: MrpMpsSearchModel,  // mps-clean
            searchViewArch: this.state.searchViewArch,  // mps-clean
            searchViewFields: this.state.searchViewFields,  // mps-clean
            searchMenuTypes: ["filter", "favorite"],  // mps-clean
            context: this.props.action?.context || {},  // mps-clean
            domain: this.props.action?.domain || [],  // mps-clean
            activateFavorite: false,
        };
    }
}

registry.category("actions").add("mrp_mps_client_action", MainComponentAction);  // mps-clean
