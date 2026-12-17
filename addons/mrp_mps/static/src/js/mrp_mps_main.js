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
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { useBus, useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { WithSearch } from "@web/search/with_search/with_search";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { MrpMpsControlPanel } from "./mrp_mps_control_panel";
import { MpsLineComponent } from "./mrp_mps_line";
import { MasterProductionScheduleModel } from "./mrp_mps_model";
import { MrpMpsSearchModel } from "./mrp_mps_search_model";
import "./mrp_mps_import_menu";
import "./mrp_mps_selection";

/** Grid body of the Master Production Schedule workspace. */
export class MainComponent extends Component {
    static template = "mrp_mps.MainComponent";
    static components = { MrpMpsControlPanel, MpsLineComponent };
    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        globalState: t.object().optional(),
        updateActionState: t.function().optional(),
        display: t.object().optional(),
        context: t.object().optional(),
        domain: t.array().optional(),
        groupBy: t.array().optional(),
        orderBy: t.array().optional(),
        searchModel: t.object().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialogService = useService("dialog");
        this.notificationService = useService("notification");
        this.ui = useService("ui");
        this.rootRef = signal.ref();
        this.model = new MasterProductionScheduleModel(this.env, {
            domain: this.props.domain || [],
            context: this.props.context || {},
        });
        this.loadedDomain = JSON.stringify(this.props.domain || []);
        onWillUpdateProps(async (nextProps) => {
            await this.reloadForDomain(nextProps.domain);
        });
        if (this.env.searchModel) {
            useBus(this.env.searchModel, "update", async () => {
                const currentDomain =
                    this.env.searchModel?.domain || this.props.domain || [];
                await this.reloadForDomain(currentDomain);
            });
        }
        onWillStart(async () => {
            await this.model.load();
        });
    }

    async reloadForDomain(domain) {
        const nextDomain = Array.isArray(domain) ? domain : [];
        const key = JSON.stringify(nextDomain);
        if (key === this.loadedDomain) {
            return;
        }
        this.loadedDomain = key;
        await this.model.load(nextDomain);
    }

    get revision() {
        return this.model.rev();
    }

    get schedules() {
        return this.model.orderedSchedules;
    }

    get dates() {
        return this.model.dates;
    }

    get groups() {
        return this.model.groups;
    }

    get periodScale() {
        return this.model.currentScale;
    }

    get periodChoices() {
        return this.model.periodChoices;
    }

    get editable() {
        return this.periodScale === this.model.manufacturingPeriod;
    }

    get pagination() {
        const start = this.model.count ? this.model.offset + 1 : 0;
        const end = Math.min(
            this.model.offset + this.schedules.length,
            this.model.count
        );
        return {
            offset: this.model.offset,
            limit: this.model.limit,
            total: this.model.count,
            start,
            end,
        };
    }

    get selectionCount() {
        return this.model.selectedIds.size;
    }

    get allSelected() {
        return (
            this.schedules.length > 0 &&
            this.schedules.every((schedule) =>
                this.model.selectedIds.has(schedule.id)
            )
        );
    }

    isSelected(scheduleId) {
        return this.model.selectedIds.has(scheduleId);
    }

    onToggleSelectAll(ev) {
        this.model.selectAll(ev.target.checked);
    }

    onToggleSelect(scheduleId, selected) {
        this.model.toggleSelection(scheduleId, selected);
    }

    async onScaleChange(scale) {
        await this.model.setScale(scale);
    }

    async onToggleGroup(key, value) {
        await this.model.toggleGroup(key, value);
    }

    _notifyError(error) {
        this.notificationService.add(String(error.message || error), {
            type: "danger",
        });
    }

    async onEditForecast(scheduleId, dateIndex, value) {
        try {
            await this.model.setForecastQty(scheduleId, dateIndex, value);
        } catch (error) {
            this._notifyError(error);
        }
    }

    async onEditReplenish(scheduleId, dateIndex, value) {
        try {
            await this.model.setReplenishQty(scheduleId, dateIndex, value);
        } catch (error) {
            this._notifyError(error);
        }
    }

    async onResetReplenish(scheduleId, dateIndex) {
        await this.model.resetReplenishQty(scheduleId, dateIndex);
    }

    async onOrderAll() {
        const ids = this.schedules
            .filter((schedule) => schedule.replenish_trigger !== "never")
            .map((schedule) => schedule.id);
        if (ids.length) {
            await this.model.orderSchedules(ids, null);
        }
    }

    async onOrderRow(scheduleId) {
        if (this.editable) {
            await this.model.orderSchedules([scheduleId], 1);
        }
    }

    _reloadOnClose() {
        return {
            onClose: async () => {
                await this.model.load();
            },
        };
    }

    async onSuggestForecast(scheduleId) {
        const action = await this.model.updateForecasts([scheduleId]);
        if (action) {
            await this.actionService.doAction(action, this._reloadOnClose());
        }
    }

    async onAddProduct() {
        await this.actionService.doAction(
            "mrp_mps.action_mrp_mps_form_view",
            this._reloadOnClose()
        );
    }

    async onOpenScheduleForm(scheduleId) {
        const action = {
            type: "ir.actions.act_window",
            res_model: "mrp.production.schedule",
            res_id: scheduleId,
            views: [[false, "form"]],
            view_mode: "form",
            target: "new",
        };
        await this.actionService.doAction(action, this._reloadOnClose());
    }

    async onOpenActualDemand(scheduleId, row) {
        const action = await this.orm.call(
            "mrp.production.schedule",
            "action_open_actual_demand_details",
            [[scheduleId], row.period_label, row.date_start, row.date_stop],
            { context: this.props.context || {} }
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    async onOpenReplenish(scheduleId, row) {
        const action = await this.orm.call(
            "mrp.production.schedule",
            "action_open_actual_replenishment_details",
            [[scheduleId], row.period_label, row.date_start, row.date_stop],
            { context: this.props.context || {} }
        );
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    async onSelectionAction(key) {
        const ids = [...this.model.selectedIds];
        if (!ids.length) {
            return;
        }
        if (key === "delete") {
            this.dialogService.add(ConfirmationDialog, {
                title: _t("Delete schedules"),
                body: _t("Delete the selected production schedules?"),
                confirmLabel: _t("Delete"),
                cancelLabel: _t("Discard"),
                confirm: async () => {
                    await this.model.unlinkSchedules(ids);
                },
            });
        } else if (key === "order") {
            await this.model.orderSchedules(ids, null);
        } else if (key === "update") {
            const action = await this.model.updateForecasts(ids);
            if (action) {
                await this.actionService.doAction(
                    action,
                    this._reloadOnClose()
                );
            }
        } else if (key === "export") {
            await this.exportSelected(ids);
        }
    }

    async exportSelected(ids) {
        await download({
            url: "/web/export/xlsx",
            data: {
                data: JSON.stringify({
                    model: "mrp.production.schedule",
                    import_compat: false,
                    context: this.props.context || {},
                    domain: [["id", "in", ids]],
                    fields: [
                        { name: "product_id", label: _t("Product") },
                        { name: "warehouse_id", label: _t("Warehouse") },
                        {
                            name: "forecast_target_qty",
                            label: _t("Safety Stock Target"),
                        },
                        {
                            name: "min_to_replenish_qty",
                            label: _t("Minimum to Replenish"),
                        },
                        {
                            name: "replenish_trigger",
                            label: _t("Replenishment Trigger"),
                        },
                    ],
                    groupby: [],
                    ids: false,
                }),
            },
        });
    }

    async onPagerChange(direction) {
        await this.model.changePage(direction);
    }
}

/** Top-level client action wrapping the search model and the workspace. */
export class MainComponentAction extends Component {
    static template = "mrp_mps.MainComponentAction";
    static components = { WithSearch, MainComponent };
    props = useProps(standardActionServiceProps);

    setup() {
        if (this.env.config) {
            this.env.config.mpsImportRecords = true;
        }
        this.actionService = useService("action");
        this.viewService = useService("view");
        this.state = proxy({
            ready: false,
            searchViewArch: "<search/>",
            searchViewFields: {},
            error: null,
        });
        onWillStart(() => this.loadSearchView());
    }

    async loadSearchView() {
        try {
            const result = await this.viewService.loadViews(
                {
                    resModel: "mrp.production.schedule",
                    views: [[false, "search"]],
                    context: this.props.action?.context || {},
                },
                { actionId: this.props.actionId, loadIrFilters: true }
            );
            this.state.searchViewArch = result.views.search.arch;
            this.state.searchViewFields = result.fields;
        } catch (error) {
            this.state.error = String(
                error && error.message ? error.message : error
            );
        } finally {
            this.state.ready = true;
        }
    }

    get withSearchProps() {
        return {
            resModel: "mrp.production.schedule",
            SearchModel: MrpMpsSearchModel,
            searchViewArch: this.state.searchViewArch,
            searchViewFields: this.state.searchViewFields,
            searchMenuTypes: ["filter", "favorite"],
            context: this.props.action?.context || {},
            domain: this.props.action?.domain || [],
            activateFavorite: false,
        };
    }
}

registry.category("actions").add("mrp_mps_client_action", MainComponentAction);