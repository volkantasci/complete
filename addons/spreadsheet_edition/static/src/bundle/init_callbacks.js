// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { helpers } from "@odoo/o-spreadsheet";
import { registry } from "@web/core/registry";

const nextId = () => helpers.UuidGenerator.uuidv4();

export const initCallbackRegistry = registry.category("initCallbackRegistry");

function resolveTargetSheet(model, preferredName, isNewSpreadsheet) {
    const activeSheetId = model.getters.getActiveSheetId();
    if (isNewSpreadsheet) {
        const hasCells = Object.keys(model.getters.getCells(activeSheetId) || {}).length > 0;
        if (!hasCells) {
            return activeSheetId;
        }
    }
    const existingNames = new Set(
        model.getters.getSheetIds().map((sid) => model.getters.getSheetName(sid))
    );
    let base = (preferredName || "Sheet").replace(/[\\/?*[\]:]/g, " ").trim().slice(0, 28) || "Sheet";
    let candidate = base;
    let idx = 2;
    while (existingNames.has(candidate)) {
        candidate = `${base.slice(0, 24)} (${idx++})`;
    }
    const newSheetId = nextId();
    const pos = model.getters.getSheetIds().length;
    model.dispatch("CREATE_SHEET", {
        sheetId: newSheetId,
        name: candidate,
        position: pos,
    });
    model.dispatch("ACTIVATE_SHEET", {
        sheetIdFrom: activeSheetId,
        sheetIdTo: newSheetId,
    });
    return newSheetId;
}

function parseGroupByToDimension(gb) {
    const [fieldName, granularity] = String(gb).split(":");
    return granularity ? { fieldName, granularity } : { fieldName };
}

initCallbackRegistry.add("insertPivot", (model, params, isNewSpreadsheet) => {
    const sheetId = resolveTargetSheet(model, params.name || "Pivot", isNewSpreadsheet);
    const pivotId = nextId();
    const columns = (params.colGroupBys || []).map(parseGroupByToDimension);
    const rows = (params.rowGroupBys || []).map(parseGroupByToDimension);
    const measures = (params.measures || ["__count"]).map((m) =>
        typeof m === "string" ? { id: m, fieldName: m } : m
    );
    const definition = {
        type: "ODOO",
        name: params.name || "Pivot",
        model: params.model,
        domain: params.domain || [],
        context: params.context || {},
        columns,
        rows,
        measures,
        sortedColumn: params.sortedColumn || undefined,
        actionXmlId: params.actionXmlId || undefined,
    };
    model.dispatch("ADD_PIVOT", { pivotId, pivot: definition });
    const formulaId = model.getters.getPivotFormulaId(pivotId);
    model.dispatch("UPDATE_CELL", {
        sheetId,
        col: 0,
        row: 0,
        content: `=PIVOT(${formulaId})`,
    });
});

initCallbackRegistry.add("insertList", (model, params, isNewSpreadsheet) => {
    const sheetId = resolveTargetSheet(model, params.name || "List", isNewSpreadsheet);
    const listId = model.getters.getNextListId();
    const definition = {
        name: params.name || "List",
        model: params.model,
        domain: params.domain || [],
        context: params.context || {},
        columns: (params.columns || [{ name: "display_name", type: "char" }]).map((c) => ({
            name: c.name,
            type: c.type || "char",
        })),
        orderBy: params.orderBy || [],
        actionXmlId: params.actionXmlId || undefined,
    };
    model.dispatch("INSERT_ODOO_LIST", {
        listId,
        definition,
        sheetId,
        col: 0,
        row: 0,
        linesNumber: params.linesNumber || 20,
        mode: "dynamic",
    });
});

initCallbackRegistry.add("insertChart", (model, params, isNewSpreadsheet) => {
    const sheetId = resolveTargetSheet(model, params.name || "Chart", isNewSpreadsheet);
    const figureId = nextId();
    const chartId = nextId();
    const mode = params.mode || "bar";
    const definition = {
        type: mode,
        title: { text: params.name || "Chart" },
        stacked: Boolean(params.stacked),
        cumulative: Boolean(params.cumulated),
        legendPosition: "top",
        dataSource: {
            type: "odoo",
            metaData: {
                resModel: params.model,
                groupBy: params.groupBy || [],
                measure: params.measure || "__count",
                order: params.order || null,
                mode,
                stacked: Boolean(params.stacked),
                cumulated: Boolean(params.cumulated),
            },
            searchParams: {
                domain: params.domain || [],
                context: params.context || {},
                groupBy: params.groupBy || [],
                orderBy: [],
            },
        },
    };
    model.dispatch("CREATE_CHART", {
        chartId,
        figureId,
        sheetId,
        col: 0,
        row: 0,
        offset: { x: 10, y: 10 },
        size: { width: 536, height: 335 },
        definition,
    });
});

initCallbackRegistry.add("insertLink", (model, params, isNewSpreadsheet) => {
    const sheetId = resolveTargetSheet(model, params.name || "Link", isNewSpreadsheet);
    const linkPayload = {
        viewType: params.viewType || "list",
        action: {
            domain: params.domain || [],
            context: params.context || {},
            modelName: params.resModel || "",
            views: [[false, params.viewType || "list"]],
        },
        name: params.name || "Odoo View",
    };
    const encoded = encodeURIComponent(JSON.stringify(linkPayload));
    const label = String(params.name || "Odoo View").replace(/[[\]]/g, "");
    model.dispatch("UPDATE_CELL", {
        sheetId,
        col: 0,
        row: 0,
        content: `[${label}](odoo://view/${encoded})`,
    });
});
