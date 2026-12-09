/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { Component, onWillStart, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useBus, useService } from "@web/core/utils/hooks";

const BASE_RENTAL_FILTER = "filter_rentals";

const LEFT_KPI_CARDS = [
    { key: "today", filterName: "filter_today", tone: "yellow", getLabel: () => _t("Today") },
    { key: "pickups", filterName: "rental_pickups", tone: "purple", getLabel: () => _t("Pickups") },
    { key: "returns", filterName: "rental_returns", tone: "pink", getLabel: () => _t("Returns") },
    { key: "late", filterName: "rental_late_orders", tone: "red", getLabel: () => _t("Late") },
];

const RIGHT_KPI_CARDS = [
    { key: "to_confirm", filterName: "rental_to_confirm", tone: "orange", getLabel: () => _t("To Confirm") },
    { key: "to_invoice", filterName: "rental_to_invoice", tone: "cyan", getLabel: () => _t("To Invoice") },
];

const ALL_CARD_FILTERS = [...LEFT_KPI_CARDS, ...RIGHT_KPI_CARDS];

function findActiveCardKey(searchModel) {
    const activeNames = new Set(
        searchModel
            .getSearchItems((item) => item.isActive && item.type === "filter")
            .map((item) => item.name)
    );
    for (const card of ALL_CARD_FILTERS) {
        if (activeNames.has(card.filterName)) {
            return card.key;
        }
    }
    return "";
}

export class RentalDashboard extends Component {
    static template = "sale_renting.RentalDashboard";

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            counts: {
                today: 0,
                pickups: 0,
                returns: 0,
                late: 0,
                to_confirm: 0,
                to_invoice: 0,
            },
            activeKey: findActiveCardKey(this.env.searchModel),
        });

        useBus(this.env.searchModel, "update", () => {
            this.state.activeKey = findActiveCardKey(this.env.searchModel);
        });
        useBus(this.env.bus, "reload", () => this.refreshCounts());

        onWillStart(() => this.refreshCounts());
    }

    get leftCards() {
        return LEFT_KPI_CARDS;
    }

    get rightCards() {
        return RIGHT_KPI_CARDS;
    }

    async refreshCounts() {
        const result = await this.orm.call("sale.order", "retrieve_rental_dashboard", []);
        this.state.counts = result || this.state.counts;
    }

    cardClass(card) {
        const value = this.state.counts[card.key] || 0;
        const classes = [`o_rental_kpi_${card.key}`];
        if (this.state.activeKey === card.key) {
            classes.push(`o_rental_kpi_tone_${card.tone}`, "active");
        } else if (value === 0) {
            classes.push("o_rental_kpi_zero");
        } else {
            classes.push(`o_rental_kpi_tone_${card.tone}`);
        }
        return classes.join(" ");
    }

    onToggleCard(card) {
        const searchModel = this.env.searchModel;
        const cardFilterSet = new Set(ALL_CARD_FILTERS.map((entry) => entry.filterName));
        const turningOff = this.state.activeKey === card.key;
        const activeItems = searchModel.getSearchItems(
            (item) => item.isActive && item.type === "filter"
        );
        for (const item of activeItems) {
            if (cardFilterSet.has(item.name)) {
                searchModel.toggleSearchItem(item.id);
            }
        }
        const rentalItem = searchModel.getSearchItems(
            (item) => item.type === "filter" && item.name === BASE_RENTAL_FILTER
        )[0];
        if (rentalItem && !rentalItem.isActive) {
            searchModel.toggleSearchItem(rentalItem.id);
        }
        if (!turningOff) {
            const targetItem = searchModel.getSearchItems(
                (item) => item.type === "filter" && item.name === card.filterName
            )[0];
            if (targetItem && !targetItem.isActive) {
                searchModel.toggleSearchItem(targetItem.id);
            }
        }
    }
}
