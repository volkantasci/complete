// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";

/**
 * One product band of the Master Production Schedule grid: the product header
 * row followed by every visible indicator row (forecast, indirect demand,
 * replenishment and stock). Cell edits are delegated to the parent model.
 */
export class MpsLineComponent extends Component {
    static template = "mrp_mps.MpsLine";
    props = useProps({
        schedule: t.object(),
        dates: t.array(),
        groups: t.object(),
        selected: t.boolean().optional(false),
        editable: t.boolean().optional(true),
        periodScale: t.string().optional("month"),
        onToggleSelect: t.function().optional(() => () => {}),
        onEditForecast: t.function().optional(() => {}),
        onEditReplenish: t.function().optional(() => {}),
        onResetReplenish: t.function().optional(() => {}),
        onOrderRow: t.function().optional(() => {}),
        onSuggestForecast: t.function().optional(() => {}),
        onOpenActualDemand: t.function().optional(() => {}),
        onOpenReplenish: t.function().optional(() => {}),
        onOpenScheduleForm: t.function().optional(() => {}),
    });

    setup() {
        this.numberFormat = new Intl.NumberFormat(undefined, {
            maximumFractionDigits: 2,
        });
    }

    formatNumber(value) {
        const numeric = Number(value || 0);
        return this.numberFormat.format(numeric);
    }

    get rows() {
        return this.props.schedule?.rows || [];
    }

    get showStartingInventory() {
        return Boolean(this.props.groups?.starting_inventory);
    }

    get showDemandForecast() {
        return Boolean(this.props.groups?.demand_forecast);
    }

    get showActualDemand() {
        return Boolean(this.props.groups?.actual_demand);
    }

    get showActualDemandY1() {
        return Boolean(this.props.groups?.actual_demand_year_minus_1);
    }

    get showActualDemandY2() {
        return Boolean(this.props.groups?.actual_demand_year_minus_2);
    }

    get showIndirectDemand() {
        return Boolean(this.props.groups?.indirect_demand);
    }

    get showIndirectActual() {
        return Boolean(this.props.groups?.indirect_actual_demand);
    }

    get showToReplenish() {
        return Boolean(this.props.groups?.to_replenish);
    }

    get showActualReplenishment() {
        return Boolean(this.props.groups?.actual_replenishment);
    }

    get showSafetyStock() {
        return Boolean(this.props.groups?.safety_stock);
    }

    get showAvailableToPromise() {
        return Boolean(this.props.groups?.available_to_promise);
    }

    get showOrderButtons() {
        return (
            this.props.editable &&
            this.props.schedule?.replenish_trigger !== "never"
        );
    }

    replenishClass(row) {
        if (row.replenish_qty_updated) {
            return "o_mps_cell_manual";
        }
        if (row.to_correct) {
            return "o_mps_cell_excessive";
        }
        if (row.to_relaunch) {
            return "o_mps_cell_under";
        }
        if (row.to_replenish || row.to_launch) {
            return "o_mps_cell_ready";
        }
        if (row.launched) {
            return "o_mps_cell_launched";
        }
        return "";
    }

    demandClass(row) {
        return this.formatNumber(row.outgoing_qty) > this.formatNumber(row.forecast_qty) ||
            Number(row.outgoing_qty || 0) > Number(row.forecast_qty || 0)
            ? "text-danger"
            : "";
    }

    onForecastInput(row, ev) {
        const value = parseFloat(ev.target.value) || 0;
        this.props.onEditForecast(row.date_index, value);
    }

    onReplenishInput(row, ev) {
        const value = parseFloat(ev.target.value) || 0;
        this.props.onEditReplenish(row.date_index, value);
    }

    onResetClick(row, ev) {
        ev.stopPropagation();
        this.props.onResetReplenish(row.date_index);
    }

    onRowOrder(row, ev) {
        ev.stopPropagation();
        this.props.onOrderRow(this.props.schedule.id, row.date_index);
    }

    onCheckboxChange(ev) {
        this.props.onToggleSelect(this.props.schedule.id, ev.target.checked);
    }

    onActualClick(row, ev) {
        ev.preventDefault();
        this.props.onOpenActualDemand(this.props.schedule.id, row);
    }

    onReplenishLinkClick(row, ev) {
        ev.preventDefault();
        this.props.onOpenReplenish(this.props.schedule.id, row);
    }

    onProductLinkClick(ev) {
        ev.preventDefault();
        this.props.onOpenScheduleForm(this.props.schedule.id);
    }

    onPencilClick(ev) {
        ev.stopPropagation();
        this.props.onSuggestForecast(this.props.schedule.id);
    }
}

