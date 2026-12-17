// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { SearchModel } from "@web/search/search_model";

const PRODUCT_KEYS = new Set(["product_id"]);
const BOM_KEYS = new Set(["bom_id"]);

/** Search model widening product and BoM terms to the whole BoM family. */
export class MrpMpsSearchModel extends SearchModel {
    _collectTerms(domain, fieldKeys) {
        const found = [];
        const walk = (node) => {
            if (!Array.isArray(node)) {
                return;
            }
            if (node.length === 3 && typeof node[0] === "string") {
                const operator = String(node[1]).toLowerCase();
                const isText = ["ilike", "like"].includes(operator);
                if (isText && fieldKeys.has(node[0])) {
                    found.push(String(node[2] || ""));
                }
                return;
            }
            for (const child of node) {
                if (Array.isArray(child)) {
                    walk(child);
                }
            }
        };
        walk(domain);
        return found;
    }

    async _findSchedules(orm, productIds) {
        return orm.searchRead(
            "mrp.production.schedule",
            [["product_id", "in", productIds]],
            ["id", "product_id"],
            { limit: 1000 }
        );
    }

    async _bomComponentIds(orm, productIds) {
        const componentIds = [];
        const boms = await orm.searchRead(
            "mrp.bom",
            [["product_id", "in", productIds]],
            ["id"],
            { limit: 1000 }
        );
        for (const bom of boms) {
            const lines = await orm.searchRead(
                "mrp.bom.line",
                [["bom_id", "=", bom.id]],
                ["product_id"],
                { limit: 1000 }
            );
            for (const line of lines) {
                if (line.product_id) {
                    componentIds.push(line.product_id[0]);
                }
            }
        }
        return componentIds;
    }

    async _expandBomFamily(domain) {
        const terms = [
            ...this._collectTerms(domain, PRODUCT_KEYS),
            ...this._collectTerms(domain, BOM_KEYS),
        ];
        if (!terms.length) {
            return null;
        }
        const targetIds = new Set();
        for (const term of terms) {
            const products = await this.orm.searchRead(
                "product.product",
                [["name", "ilike", term]],
                ["id"],
                { limit: 1000 }
            );
            const productIds = products.map((row) => row.id);
            if (!productIds.length) {
                continue;
            }
            const schedules = await this._findSchedules(this.orm, productIds);
            schedules.forEach((row) => targetIds.add(row.product_id[0]));
            const componentIds = await this._bomComponentIds(
                this.orm,
                productIds
            );
            componentIds.forEach((id) => targetIds.add(id));
        }
        if (!targetIds.size) {
            return null;
        }
        return [["product_id", "in", [...targetIds]]];
    }

    async _getExpandedDomain() {
        const base = this.domain;
        if (!base.length) {
            return base;
        }
        const extra = await this._expandBomFamily(base);
        if (!extra) {
            return base;
        }
        return [...base, ...extra];
    }
}