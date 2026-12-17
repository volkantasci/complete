// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { SearchModel } from "@web/search/search_model";

const PRODUCT_KEYS = new Set(["product_id"]);
const BOM_KEYS = new Set(["bom_id"]);

/**
 * Search model for the Master Production Schedule workspace.
 *
 * Text clauses on ``product_id`` / ``bom_id`` are widened to the BoM family:
 * the parent product, its BoM schedules and every component schedule of the
 * matching BoMs, so a component stays visible with its parent assembly.
 */
export class MrpMpsSearchModel extends SearchModel {
    _scanClauses(node, accepted, found) {
        if (!Array.isArray(node)) {
            return;
        }
        if (node.length === 3 && typeof node[0] === "string") {
            const operator = String(node[1]).toLowerCase();
            if (accepted.has(node[0]) && ["ilike", "like"].includes(operator)) {
                found.push(String(node[2] || ""));
            }
            return;
        }
        for (const child of node) {
            if (Array.isArray(child)) {
                this._scanClauses(child, accepted, found);
            }
        }
    }

    async _expandBomFamily(domain) {
        const terms = [];
        this._scanClauses(domain, PRODUCT_KEYS, terms);
        this._scanClauses(domain, BOM_KEYS, terms);
        if (!terms.length) {
            return null;
        }
        const orm = this.orm;
        const targetIds = new Set();
        for (const term of terms) {
            const products = await orm.searchRead(
                "product.product",
                [["name", "ilike", term]],
                ["id"],
                { limit: 1000 }
            );
            const productIds = products.map((row) => row.id);
            if (!productIds.length) {
                continue;
            }
            const schedules = await orm.searchRead(
                "mrp.production.schedule",
                [["product_id", "in", productIds]],
                ["id", "product_id"],
                { limit: 1000 }
            );
            schedules.forEach((row) => targetIds.add(row.product_id[0]));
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
                        targetIds.add(line.product_id[0]);
                    }
                }
            }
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

