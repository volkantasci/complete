// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import {
    CompleteAnalyticGridController,
    completeAnalyticGridView,
} from "@analytic_enterprise/analytic_line_grid_view";

// Values within this epsilon of zero are treated as neutral (matches the
// base grid's zero threshold).
const ZERO_EPSILON = 1e-6;

/**
 * Controller for the margin analytic grids (`margin_analytic_line_grid`).
 *
 * Extends Complete's analytic reporting grid with the semantic margin
 * coloring of the Sale Project Enterprise margin grids (R19):
 *
 * - section totals: `text-bg-success` when positive, `text-bg-danger`
 *   when negative, neutral surface when zero;
 * - grand total footer badge: translucent success/danger badge;
 * - section monthly cells and footer column totals: `text-success` /
 *   `text-danger` tones;
 * - detail leaf rows: neutral text (the margin grid stylesheet suppresses
 *   the base grid's red leaf noise via the `o_grid_margin_leaf` marker).
 */
export class MarginAnalyticGridController extends CompleteAnalyticGridController {
    get rendererProps() {
        return {
            ...super.rendererProps,
            getCellMeta: this.getCellMeta.bind(this),
            getSectionMeta: this.getSectionMeta.bind(this),
            getColumnTotalMeta: this.getColumnTotalMeta.bind(this),
            getGrandTotalMeta: this.getGrandTotalMeta.bind(this),
        };
    }

    /**
     * Return the semantic tone ("success" / "danger") for a margin value,
     * or null when the value is neutral (zero).
     */
    _marginTone(value) {
        const amount = Number(value || 0);
        if (amount > ZERO_EPSILON) {
            return "success";
        }
        if (amount < -ZERO_EPSILON) {
            return "danger";
        }
        return null;
    }

    /**
     * Detail leaf cells are marked so the stylesheet keeps their text
     * neutral instead of the base grid's red negative-value noise.
     */
    getCellMeta(row, colIdx) {
        return { className: "o_grid_margin_leaf" };
    }

    getSectionMeta(section) {
        const tone = this._marginTone(section.total);
        let totalClass;
        if (tone === "success") {
            totalClass = "text-bg-success";
        } else if (tone === "danger") {
            totalClass = "text-bg-danger";
        } else {
            totalClass = "o_grid_margin_zero bg-200";
        }
        const colTotals = section.colTotals || [];
        const daily = (this.model.state.columns || []).map((col, colIdx) => {
            const cellTone = this._marginTone(colTotals[colIdx]);
            return cellTone ? { tone: cellTone } : {};
        });
        return { totalClass, daily };
    }

    getColumnTotalMeta(colIdx) {
        const tone = this._marginTone((this.model.state.colTotals || [])[colIdx]);
        return tone ? { tone } : {};
    }

    getGrandTotalMeta() {
        const tone = this._marginTone(this.model.state.grandTotal);
        if (tone === "success") {
            return { boxClass: "text-bg-success bg-opacity-75" };
        }
        if (tone === "danger") {
            return { boxClass: "text-bg-danger bg-opacity-75" };
        }
        // Zero grand total: fall back to the base grid's neutral box.
        return {};
    }
}

export const marginAnalyticGridView = {
    ...completeAnalyticGridView,
    Controller: MarginAnalyticGridController,
};

registry.category("views").add("margin_analytic_line_grid", marginAnalyticGridView);