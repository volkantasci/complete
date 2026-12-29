// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";

import { groupAttributeValues } from "@pos_enterprise/prep_display/prep_display_attributes";
import {
    clearPendingPrepContext,
    mergePendingPrepContext,
    setPendingPrepContext,
} from "@pos_enterprise/pos/prep_sync_context";

describe.current.tags("headless");

describe("R3 preparation context kept on the order during sync", () => {
    test("preparation and silent flags reach the sync context through the hook", () => {
        const order = { uiState: {} };
        setPendingPrepContext(order, true);
        expect(order.uiState.unsentPrepDisplayContext).toEqual({
            preparation: true,
            silent: true,
        });
        const context = mergePendingPrepContext(
            { config_id: 1, device_identifier: "d", preparation: false, silent: false },
            [order]
        );
        expect(context.preparation).toBe(true);
        expect(context.silent).toBe(true);
        expect(context.config_id).toBe(1);
    });

    test("a second sync during the pending state keeps the flags", () => {
        const order = { uiState: {} };
        setPendingPrepContext(order, true);
        mergePendingPrepContext({}, [order]);
        const second = mergePendingPrepContext({ config_id: 1 }, [order]);
        expect(second.preparation).toBe(true);
        expect(second.silent).toBe(true);
    });

    test("after the sync completes the pending context is cleared", () => {
        const order = { uiState: {} };
        setPendingPrepContext(order, true);
        clearPendingPrepContext([order]);
        expect(order.uiState.unsentPrepDisplayContext).toBe(undefined);
        const later = mergePendingPrepContext({ config_id: 1 }, [order]);
        expect(later.preparation).toBe(undefined);
        expect(later.silent).toBe(undefined);
    });

    test("orders without pending context leave the base context untouched", () => {
        const context = { config_id: 3 };
        expect(mergePendingPrepContext(context, [{ uiState: {} }])).toEqual({ config_id: 3 });
    });
});

describe("R4 order-line attributes grouped by attribute definition", () => {
    const attributes = [
        { id: 10, name: "Color" },
        { id: 11, name: "Size" },
    ];
    const attributeValues = [
        { id: 101, attribute_id: [10, "Color"], name: "Red" },
        { id: 102, attribute_id: [10, "Color"], name: "Blue" },
        { id: 201, attribute_id: [11, "Size"], name: "Large" },
    ];

    test("two values of the same attribute merge into one entry joined by a comma", () => {
        const entries = groupAttributeValues([101, 102], attributes, attributeValues);
        expect(entries.length).toBe(1);
        expect(entries[0].id).toBe(10);
        expect(entries[0].name).toBe("Color");
        expect(entries[0].values).toBe("Red, Blue");
    });

    test("values of different attributes create separate entries", () => {
        const entries = groupAttributeValues([101, 201], attributes, attributeValues);
        expect(entries.length).toBe(2);
        expect(entries.map((entry) => entry.id)).toEqual([10, 11]);
        expect(entries.map((entry) => entry.name)).toEqual(["Color", "Size"]);
    });

    test("a value without attribute definition is grouped under the empty identifier", () => {
        const entries = groupAttributeValues(
            [{ name: "Custom value" }, { name: "Other custom" }],
            attributes,
            attributeValues
        );
        expect(entries.length).toBe(1);
        expect(entries[0].id).toBe("");
        expect(entries[0].values).toBe("Custom value, Other custom");
    });
});
