// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";

class ValuationChart extends Component {
    static template = "equity." + "ValuationChart";
    props = useProps({
        companyName: t.string().optional(),
        currency: t.any().optional(),
        kpis: t.any().optional(),
        chart: t.any().optional(),
    });

    setup() {
        this.chart = useChart(() => this.getChartConfig());
    }

    formatAmount(value, currency) {
        const amount = Number(value || 0);
        const symbol = currency?.symbol || "";
        const decimals = currency?.decimal_places ?? 2;
        const formatted = Math.abs(amount).toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
        const sign = amount < 0 ? "-" : "";
        return currency?.position === "after"
            ? sign + formatted + " " + symbol
            : sign + symbol + formatted;
    }

    getChartConfig() {
        const chart = this.props.chart || {};
        const currency = this.props.currency || {};
        const labels = chart.labels || [];
        const yourValues = chart.yourValues || [];
        const totalValues = chart.totalValues || [];
        return {
            type: "line",
            data: {
                labels,
                datasets: [
                    {
                        label: "Your Value",
                        data: yourValues,
                        borderColor: "#36A2EB",
                        backgroundColor: "rgba(54, 162, 235, 0.08)",
                        fill: true,
                        tension: 0.25,
                        pointRadius: 2,
                        borderWidth: 2,
                    },
                    {
                        label: "Total Value",
                        data: totalValues,
                        borderColor: "#FF6384",
                        backgroundColor: "rgba(255, 99, 132, 0.05)",
                        fill: false,
                        tension: 0.25,
                        pointRadius: 2,
                        borderWidth: 2,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { display: true, align: "center", position: "top" },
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

export { ValuationChart };

const portalChartRegistry = registry.category("public_components");
portalChartRegistry.add("equity.ValuationChart", ValuationChart);
