// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { SearchModel } from "@web/search/search_model";  // mps-clean

const PRODUCT_KEYS = new Set(["product_id"]);  // mps-clean
const BOM_KEYS = new Set(["bom_id"]);  // mps-clean

/** Search model widening product and BoM terms to the whole BoM family. */
export class MrpMpsSearchModel extends SearchModel {  // mps-clean
    _collectTerms(domain, fieldKeys) {  // mps-clean
        const found = [];
        const walk = (node) => {
            if (!Array.isArray(node)) {  // mps-clean
                return;
            }
            if (node.length === 3 && typeof node[0] === "string") {  // mps-clean
                const operator = String(node[1]).toLowerCase();  // mps-clean
                const isText = ["ilike", "like"].includes(operator);  // mps-clean
                if (isText && fieldKeys.has(node[0])) {  // mps-clean
                    found.push(String(node[2] || ""));  // mps-clean
                }
                return;
            }
            for (const child of node) {  // mps-clean
                if (Array.isArray(child)) {  // mps-clean
                    walk(child);
                }
            }
        };
        walk(domain);
        return found;
    }

    async _findSchedules(orm, productIds) {  // mps-clean
        return orm.searchRead(
            "mrp.production.schedule",  // mps-clean
            [["product_id", "in", productIds]],  // mps-clean
            ["id", "product_id"],
            { limit: 1000 }
        );
    }

    async _bomComponentIds(orm, productIds) {  // mps-clean
        const componentIds = [];
        const boms = await orm.searchRead(  // mps-clean
            "mrp.bom",
            [["product_id", "in", productIds]],  // mps-clean
            ["id"],
            { limit: 1000 }
        );
        for (const bom of boms) {
            const lines = await orm.searchRead(  // mps-clean
                "mrp.bom.line",
                [["bom_id", "=", bom.id]],  // mps-clean
                ["product_id"],
                { limit: 1000 }
            );
            for (const line of lines) {  // mps-clean
                if (line.product_id) {
                    componentIds.push(line.product_id[0]);  // mps-clean
                }
            }
        }
        return componentIds;
    }

    async _expandBomFamily(domain) {  // mps-clean
        const terms = [
            ...this._collectTerms(domain, PRODUCT_KEYS),  // mps-clean
            ...this._collectTerms(domain, BOM_KEYS),  // mps-clean
        ];
        if (!terms.length) {
            return null;
        }
        const targetIds = new Set();  // mps-clean
        for (const term of terms) {  // mps-clean
            const products = await this.orm.searchRead(  // mps-clean
                "product.product",
                [["name", "ilike", term]],  // mps-clean
                ["id"],
                { limit: 1000 }
            );
            const productIds = products.map((row) => row.id);  // mps-clean
            if (!productIds.length) {
                continue;
            }
            const schedules = await this._findSchedules(this.orm, productIds);  // mps-clean
            schedules.forEach((row) => targetIds.add(row.product_id[0]));  // mps-clean
            const componentIds = await this._bomComponentIds(  // mps-clean
                this.orm,
                productIds
            );
            componentIds.forEach((id) => targetIds.add(id));  // mps-clean
        }
        if (!targetIds.size) {
            return null;
        }
        return [["product_id", "in", [...targetIds]]];  // mps-clean
    }

    async _getExpandedDomain() {  // mps-clean
        const base = this.domain;
        if (!base.length) {
            return base;
        }
        const extra = await this._expandBomFamily(base);  // mps-clean
        if (!extra) {
            return base;
        }
        return [...base, ...extra];  // mps-clean
    }
}
