// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";  // mps-clean

/** One product band of the MPS grid with its visible indicator rows. */
export class MpsLineComponent extends Component {  // mps-clean
    static template = "mrp_mps.MpsLine";  // mps-clean
    props = useProps({
        schedule: t.object(),
        dates: t.array(),
        groups: t.object(),
        selected: t.boolean().optional(false),  // mps-clean
        editable: t.boolean().optional(true),  // mps-clean
        periodScale: t.string().optional("month"),  // mps-clean
        onToggleSelect: t.function().optional(() => () => {}),  // mps-clean
        onEditForecast: t.function().optional(() => {}),  // mps-clean
        onEditReplenish: t.function().optional(() => {}),  // mps-clean
        onResetReplenish: t.function().optional(() => {}),  // mps-clean
        onOrderRow: t.function().optional(() => {}),  // mps-clean
        onSuggestForecast: t.function().optional(() => {}),  // mps-clean
        onOpenActualDemand: t.function().optional(() => {}),  // mps-clean
        onOpenReplenish: t.function().optional(() => {}),  // mps-clean
        onOpenScheduleForm: t.function().optional(() => {}),  // mps-clean
    });

    setup() {
        this.numberFormat = new Intl.NumberFormat(undefined, {  // mps-clean
            maximumFractionDigits: 2,
        });
    }

    formatNumber(value) {
        return this.numberFormat.format(Number(value || 0));  // mps-clean
    }

    isZero(value) {
        return Number(value || 0) === 0;  // mps-clean
    }

    zeroClass(value) {
        return this.isZero(value) ? "o_mps_zero" : "";  // mps-clean
    }

    get rows() {
        return this.props.schedule?.rows || [];  // mps-clean
    }

    get showStartingInventory() {  // mps-clean
        return Boolean(this.props.groups?.starting_inventory);  // mps-clean
    }

    get showDemandForecast() {  // mps-clean
        return Boolean(this.props.groups?.demand_forecast);  // mps-clean
    }

    get showActualDemand() {
        return Boolean(this.props.groups?.actual_demand);  // mps-clean
    }

    get showActualDemandY1() {  // mps-clean
        return Boolean(this.props.groups?.actual_demand_year_minus_1);  // mps-clean
    }

    get showActualDemandY2() {  // mps-clean
        return Boolean(this.props.groups?.actual_demand_year_minus_2);  // mps-clean
    }

    get showIndirectDemand() {  // mps-clean
        return Boolean(this.props.groups?.indirect_demand);  // mps-clean
    }

    get showIndirectActual() {  // mps-clean
        return Boolean(this.props.groups?.indirect_actual_demand);  // mps-clean
    }

    get showToReplenish() {
        return Boolean(this.props.groups?.to_replenish);  // mps-clean
    }

    get showActualReplenishment() {  // mps-clean
        return Boolean(this.props.groups?.actual_replenishment);  // mps-clean
    }

    get showSafetyStock() {
        return Boolean(this.props.groups?.safety_stock);  // mps-clean
    }

    get showAvailableToPromise() {  // mps-clean
        return Boolean(this.props.groups?.available_to_promise);  // mps-clean
    }

    get showOrderButtons() {
        return (
            this.props.editable &&
            this.props.schedule?.replenish_trigger !== "never"  // mps-clean
        );
    }

    replenishClass(row) {
        const classes = [];  // mps-clean
        if (row.replenish_qty_updated) {  // mps-clean
            classes.push("o_mps_cell_manual", "o_mps_manual_override");  // mps-clean
        } else if (row.to_correct) {
            classes.push("o_mps_cell_excessive", "o_mps_to_correct");  // mps-clean
        } else if (row.to_relaunch) {
            classes.push("o_mps_cell_under", "o_mps_to_relaunch");  // mps-clean
        } else if (row.to_replenish || row.to_launch) {  // mps-clean
            classes.push("o_mps_cell_ready", "o_mps_to_launch");  // mps-clean
        } else if (row.launched) {
            classes.push("o_mps_cell_launched", "o_mps_launched");  // mps-clean
        }
        if (this.isZero(row.replenish_qty)) {
            classes.push("o_mps_zero");  // mps-clean
        }
        return classes.join(" ");  // mps-clean
    }

    demandClass(row) {
        const actual = Number(row.outgoing_qty || 0);  // mps-clean
        const forecast = Number(row.forecast_qty || 0);  // mps-clean
        const classes = [];  // mps-clean
        if (actual > forecast) {
            classes.push("text-danger");  // mps-clean
        }
        if (this.isZero(actual)) {
            classes.push("o_mps_zero");  // mps-clean
        }
        return classes.join(" ");  // mps-clean
    }

    stockClass(row) {
        const stock = Number(row.safety_stock_qty || 0);  // mps-clean
        if (stock < 0) {
            return "text-danger fw-bold o_mps_negative_stock";  // mps-clean
        }
        return this.zeroClass(stock);  // mps-clean
    }

    onForecastInput(row, ev) {  // mps-clean
        const text = String(ev.target.value ?? "").trim();  // mps-clean
        const quantity = Number(text);  // mps-clean
        if (!text || !Number.isFinite(quantity)) {  // mps-clean
            ev.target.value = String(Number(row.forecast_qty || 0));  // mps-clean
            return;
        }
        this.props.onEditForecast(  // mps-clean
            this.props.schedule.id,
            row.date_index,
            quantity
        );
    }

    onReplenishInput(row, ev) {  // mps-clean
        const text = String(ev.target.value ?? "").trim();  // mps-clean
        const quantity = Number(text);  // mps-clean
        if (!text || !Number.isFinite(quantity)) {  // mps-clean
            ev.target.value = String(Number(row.replenish_qty || 0));  // mps-clean
            return;
        }
        this.props.onEditReplenish(  // mps-clean
            this.props.schedule.id,
            row.date_index,
            quantity
        );
    }

    onResetClick(row, ev) {
        ev.stopPropagation();
        this.props.onResetReplenish(this.props.schedule.id, row.date_index);  // mps-clean
    }

    onRowOrder(row, ev) {
        ev.stopPropagation();
        this.props.onOrderRow(this.props.schedule.id);  // mps-clean
    }

    onCheckboxChange(ev) {
        this.props.onToggleSelect(this.props.schedule.id, ev.target.checked);  // mps-clean
    }

    onActualClick(row, ev) {
        ev.preventDefault();
        this.props.onOpenActualDemand(this.props.schedule.id, row);  // mps-clean
    }

    onReplenishLinkClick(row, ev) {  // mps-clean
        ev.preventDefault();
        this.props.onOpenReplenish(this.props.schedule.id, row);  // mps-clean
    }

    onProductLinkClick(ev) {
        ev.preventDefault();
        this.props.onOpenScheduleForm(this.props.schedule.id);  // mps-clean
    }

    onEditScheduleClick(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.props.onOpenScheduleForm(this.props.schedule.id);  // mps-clean
    }

    onPencilClick(ev) {
        ev.stopPropagation();
        this.props.onSuggestForecast(this.props.schedule.id);  // mps-clean
    }
}
