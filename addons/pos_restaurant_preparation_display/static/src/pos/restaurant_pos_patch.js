/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { InternalNoteButton } from "@point_of_sale/app/screens/product_screen/control_buttons/orderline_note_button/orderline_note_button";
import { rpc } from "@web/core/network/rpc";

patch(PosStore.prototype, {
    async onPrepLinesSynced(prepLinePairs) {
        await super.onPrepLinesSynced(...arguments);
        if (prepLinePairs && prepLinePairs.length) {
            try {
                await rpc("/pos/preparation-display/apply-stage", {
                    line_pairs: prepLinePairs,
                });
            } catch (error) {
                console.warn("Preparation stage sync failed:", error);
            }
        }
    },
    async fireCourse(course) {
        const result = await super.fireCourse(...arguments);
        const order = course?.order_id;
        if (order && typeof this.syncAllOrders === "function") {
            try {
                await this.syncAllOrders({ orders: [order] });
            } catch (error) {
                console.warn("Order sync after course fire failed:", error);
            }
        }
        if (course && course.id) {
            try {
                await rpc("/pos/preparation-display/fire-course", {
                    order_id: typeof order?.id === "number" ? order.id : false,
                    course_id: course.id,
                });
            } catch (error) {
                console.warn("Course fire relay failed:", error);
            }
        }
        return result;
    },
});

patch(InternalNoteButton.prototype, {
    async onClick() {
        const result = await super.onClick(...arguments);
        this.noteHistory = this.noteHistory || [];
        if (result && typeof result.inputNote !== "undefined") {
            this.noteHistory.push({
                oldNote: result.oldNote,
                inputNote: result.inputNote,
                at: Date.now(),
            });
        }
        return result;
    },
});
