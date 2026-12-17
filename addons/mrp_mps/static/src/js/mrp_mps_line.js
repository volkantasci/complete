// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";

/** One product band of the MPS grid with its visible indicator rows. */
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
        return this.numberFormat.format(Number(value || 0));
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
            return "o_mps_cell_manual o_mps_manual_override";
        }
        if (row.to_correct) {
            return "o_mps_cell_excessive o_mps_to_correct";
        }
        if (row.to_relaunch) {
            return "o_mps_cell_under o_mps_to_relaunch";
        }
        if (row.to_replenish || row.to_launch) {
            return "o_mps_cell_ready o_mps_to_launch";
        }
        if (row.launched) {
            return "o_mps_cell_launched o_mps_launched";
        }
        return "";
    }

    demandClass(row) {
        const actual = Number(row.outgoing_qty || 0);
        const forecast = Number(row.forecast_qty || 0);
        return actual > forecast ? "text-danger" : "";
    }

    stockClass(row) {
        return Number(row.safety_stock_qty || 0) < 0
            ? "text-danger fw-bold o_mps_negative_stock"
            : "";
    }

    onForecastInput(row, ev) {
        const text = String(ev.target.value ?? "").trim();
        const quantity = Number(text);
        if (!text || !Number.isFinite(quantity)) {
            ev.target.value = String(Number(row.forecast_qty || 0));
            return;
        }
        this.props.onEditForecast(
            this.props.schedule.id,
            row.date_index,
            quantity
        );
    }

    onReplenishInput(row, ev) {
        const text = String(ev.target.value ?? "").trim();
        const quantity = Number(text);
        if (!text || !Number.isFinite(quantity)) {
            ev.target.value = String(Number(row.replenish_qty || 0));
            return;
        }
        this.props.onEditReplenish(
            this.props.schedule.id,
            row.date_index,
            quantity
        );
    }

    onResetClick(row, ev) {
        ev.stopPropagation();
        this.props.onResetReplenish(this.props.schedule.id, row.date_index);
    }

    onRowOrder(row, ev) {
        ev.stopPropagation();
        this.props.onOrderRow(this.props.schedule.id);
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

    onEditScheduleClick(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.props.onOpenScheduleForm(this.props.schedule.id);
    }

    onPencilClick(ev) {
        ev.stopPropagation();
        this.props.onSuggestForecast(this.props.schedule.id);
    }
}