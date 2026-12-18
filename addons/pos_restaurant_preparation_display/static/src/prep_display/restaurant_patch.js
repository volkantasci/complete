/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";  // pdis-bridge
import { Order, PrepDisplay } from "@pos_enterprise/prep_display/prep_display";  // pdis-bridge

function rawId(value) {
    if (Array.isArray(value)) {  // pdis-bridge
        return value[0] === undefined ? null : value[0];  // pdis-bridge
    }
    if (value && typeof value === "object") {  // pdis-bridge
        return value.id === undefined ? null : value.id;  // pdis-bridge
    }
    return value === undefined || value === null || value === false || value === "" ? null : value;  // pdis-bridge
}

function matchRecord(list, id) {  // pdis-bridge
    if (id === null) {
        return null;
    }
    for (const rec of list || []) {  // pdis-bridge
        if (Number(rawId(rec?.id)) === Number(id)) {  // pdis-bridge
            return rec;
        }
    }
    return null;
}

function findLineCourse(line, extra) {  // pdis-bridge
    const orderLine = line?.orderline || line || {};  // pdis-bridge
    const raw = orderLine.course_id ?? line?.course_id ?? null;  // pdis-bridge
    const id = rawId(raw);
    if (id === null) {
        return null;
    }
    const found = matchRecord(extra?.courses, id);  // pdis-bridge
    if (found) {
        return found;
    }
    if (raw && typeof raw === "object" && !Array.isArray(raw)) {  // pdis-bridge
        return raw;
    }
    return { id, name: Array.isArray(raw) ? raw[1] : "" };  // pdis-bridge
}

function firstCardCourse(card) {  // pdis-bridge
    for (const line of card?.lines || []) {  // pdis-bridge
        const course = findLineCourse(line, card?.extra);  // pdis-bridge
        if (course) {
            return course;
        }
    }
    return null;
}

function courseKeyOf(card) {  // pdis-bridge
    const course = firstCardCourse(card);  // pdis-bridge
    return course ? String(rawId(course)) : "";  // pdis-bridge
}

patch(PrepDisplay.prototype, {  // pdis-bridge
    getFilteredOrdersKey(order) {  // pdis-bridge
        const base = super.getFilteredOrdersKey(...arguments);  // pdis-bridge
        const key = courseKeyOf(order);  // pdis-bridge
        return key ? base + "-c" + key : base;  // pdis-bridge
    },
    getOrderlineInfo(orderline) {  // pdis-bridge
        const info = super.getOrderlineInfo(...arguments);  // pdis-bridge
        if (!orderline) {
            return info;
        }
        const extra = orderline.card?.extra || orderline.extra || null;  // pdis-bridge
        const course = findLineCourse(orderline, extra);  // pdis-bridge
        return Object.assign({}, info, {  // pdis-bridge
            course,
            pending: Boolean(course && !course.fired),  // pdis-bridge
        });
    },
});

patch(Order.prototype, {
    get tableRecord() {
        const raw = this.order?.table_id;  // pdis-bridge
        const id = rawId(raw);
        if (id === null) {
            return null;
        }
        const found = matchRecord(this.card?.extra?.tables, id);  // pdis-bridge
        if (found) {
            return found;
        }
        return { id, table_number: Array.isArray(raw) ? raw[1] : raw };  // pdis-bridge
    },
    get cardCourse() {
        return firstCardCourse(this.card);  // pdis-bridge
    },
    get isPending() {
        const course = this.cardCourse;  // pdis-bridge
        return Boolean(course && !course.fired);  // pdis-bridge
    },
    get headerLabel() {
        const base = super.headerLabel;  // pdis-bridge
        const table = this.tableRecord;  // pdis-bridge
        const course = this.cardCourse;  // pdis-bridge
        let label = "";
        if (table && table.table_number !== undefined && table.table_number !== false && table.table_number !== "") {  // pdis-bridge
            label = "T" + table.table_number;  // pdis-bridge
        }
        if (course) {
            const suffix = course.index ? "C" + course.index : course.name || "";  // pdis-bridge
            if (label && suffix) {
                label = label + " - " + suffix;  // pdis-bridge
            } else if (!label) {
                label = suffix;
            }
        }
        return label || base;
    },
    get cardColor() {
        const tableId = rawId(this.order?.table_id);  // pdis-bridge
        if (tableId !== null) {
            const visible = this.service?.getVisibleCards ? this.service.getVisibleCards() : [];  // pdis-bridge
            const sameTable = visible.filter((card) => Number(rawId(card?.order?.table_id)) === Number(tableId));  // pdis-bridge
            if (sameTable.length > 1) {  // pdis-bridge
                const idx = Number(tableId) % 9 || 4;  // pdis-bridge
                return "o_pdis_card_color_" + idx;  // pdis-bridge
            }
        }
        return super.cardColor;
    },
});
