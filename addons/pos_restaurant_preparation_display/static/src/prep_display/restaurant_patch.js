/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { Order, PrepDisplay } from "@pos_enterprise/prep_display/prep_display";

function lineCourse(line) {
    const orderline = line?.pos_order_line_id || line?.orderline || line;
    return orderline?.course_id || line?.course_id || null;
}

function cardLines(src) {
    const raw = typeof src?.getLines === "function" ? src.getLines() : src?.prep_line_ids;
    return Array.isArray(raw) ? raw : [];
}

function cardCourse(src) {
    for (const line of cardLines(src)) {
        const course = lineCourse(line);
        if (course) {
            return course;
        }
    }
    return null;
}

function courseKey(src) {
    const course = cardCourse(src);
    return course ? String(course.id ?? course) : "";
}

patch(PrepDisplay.prototype, {
    getFilteredOrdersKey(order) {
        const baseKey = super.getFilteredOrdersKey(...arguments);
        const key = courseKey(order);
        return key ? baseKey + "-c" + key : baseKey;
    },
    getOrderlineInfo(orderline) {
        const info = super.getOrderlineInfo(...arguments);
        if (!orderline) {
            return info;
        }
        const course = lineCourse(orderline);
        return Object.assign({}, info, {
            course,
            pending: Boolean(course && !course.fired),
        });
    },
});

patch(Order.prototype, {
    get cardCourse() {
        return cardCourse(this);
    },
    get isPending() {
        const course = cardCourse(this);
        return Boolean(course && !course.fired);
    },
    get headerLabel() {
        const base = super.headerLabel;
        const course = cardCourse(this);
        const index = course?.index || course?.course_id?.sequence;
        if (base && index && !String(base).includes("- C")) {
            return base + " - C" + index;
        }
        return base;
    },
    get cardColor() {
        const order = this.card?.order || this.order;
        const table = order?.table_id;
        if (table) {
            const value = typeof table === "number" ? table : table.id;
            if (value) {
                return "o_pdis_card_color_" + (value % 9 || 4);
            }
        }
        return super.cardColor;
    },
});
