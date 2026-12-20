// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useChart } from "@web/core/utils/chart_hook";

const PALETTE = ["#714B67", "#017E84", "#F59E0B", "#17A2B8", "#EF4444", "#6C757D"];

function sampleSeries() {
    const labels = [];
    const values = [];
    const now = new Date();
    for (let index = 11; index >= 0; index--) {
        const date = new Date(now.getFullYear(), now.getMonth() - index, 1);
        labels.push(date.toISOString().slice(0, 10));
        values.push({ x: date.toISOString().slice(0, 10), y: 100000 + (11 - index) * 15000 });
    }
    return [
        {
            partner_id: 0,
            name: "Sample Company",
            currency: { symbol: "$", position: "before", decimal_places: 2 },
            values,
            last_valuation: 265000,
        },
    ];
}

class ValuationChartAction extends Component {
    static template = "equity." + "ValuationChartAction";
    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.chart = useChart(() => this.getChartConfig());
        this.state = proxy({
            loading: true,
            error: false,
            series: [],
            sample: false,
        });
        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.state.loading = true;
        try {
            const series = await this.orm.call(
                "equity.valuation",
                "get_all_partners_valuation_chart_data",
                []
            );
            if (series && series.length) {
                this.state.series = series;
                this.state.sample = false;
            } else {
                this.state.series = sampleSeries();
                this.state.sample = true;
            }
        } catch (error) {
            this.state.error = String(error?.message || error);
        } finally {
            this.state.loading = false;
        }
    }

    colorFor(index) {
        return PALETTE[index % PALETTE.length];
    }

    formatLabel(isoDate) {
        const date = new Date(isoDate);
        if (Number.isNaN(date.getTime())) {
            return isoDate;
        }
        return date.toLocaleDateString(undefined, { month: "short", year: "numeric" });
    }

    formatAmount(value, currency) {
        const amount = Number(value || 0);
        const symbol = currency?.symbol || "";
        const formatted = Math.abs(amount).toLocaleString(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        });
        const sign = amount < 0 ? "-" : "";
        return currency?.position === "after"
            ? sign + formatted + " " + symbol
            : sign + symbol + formatted;
    }

    getChartConfig() {
        const series = this.state.series || [];
        const labels = (series[0]?.values || []).map((point) => this.formatLabel(point.x));
        const currency = series[0]?.currency;
        return {
            type: "line",
            data: {
                labels,
                datasets: series.map((item, index) => {
                    const color = this.colorFor(index);
                    return {
                        label: item.name,
                        data: (item.values || []).map((point) => point.y),
                        borderColor: color,
                        backgroundColor: color + "22",
                        fill: false,
                        tension: 0.25,
                        pointRadius: 2,
                        borderWidth: 2,
                    };
                }),
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { display: true },
                    tooltip: {
                        callbacks: {
                            label: (context) =>
                                context.dataset.label +
                                ": " +
                                this.formatAmount(context.parsed.y, currency),
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: (value) => this.formatAmount(value, currency),
                        },
                    },
                },
            },
        };
    }
}

export { ValuationChartAction };

const valuationChartRegistry = registry.category("actions");
valuationChartRegistry.add("equity.ValuationChart", ValuationChartAction);
