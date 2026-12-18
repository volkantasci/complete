/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";  // pdis-bridge
import { PosStore } from "@point_of_sale/app/services/pos_store";  // pdis-bridge
import { InternalNoteButton } from "@point_of_sale/app/screens/product_screen/control_buttons/orderline_note_button/orderline_note_button";  // pdis-bridge
import { rpc } from "@web/core/network/rpc";  // pdis-bridge

patch(PosStore.prototype, {  // pdis-bridge
    async onPrepLinesSynced(prepLinePairs) {  // pdis-bridge
        await super.onPrepLinesSynced(...arguments);  // pdis-bridge
        if (prepLinePairs && prepLinePairs.length) {  // pdis-bridge
            try {
                await rpc("/pos/preparation-display/apply-stage", {  // pdis-bridge
                    line_pairs: prepLinePairs,  // pdis-bridge
                });
            } catch (error) {
                console.warn("Preparation stage sync failed:", error);  // pdis-bridge
            }
        }
    },
    async fireCourse(course) {  // pdis-bridge
        const result = await super.fireCourse(...arguments);  // pdis-bridge
        const order = course?.order_id;  // pdis-bridge
        if (order && typeof this.syncAllOrders === "function") {  // pdis-bridge
            try {
                await this.syncAllOrders({ orders: [order] });  // pdis-bridge
            } catch (error) {
                console.warn("Order sync after course fire failed:", error);  // pdis-bridge
            }
        }
        if (course && course.id) {  // pdis-bridge
            try {
                await rpc("/pos/preparation-display/fire-course", {  // pdis-bridge
                    order_id: typeof order?.id === "number" ? order.id : false,  // pdis-bridge
                    course_id: course.id,
                });
            } catch (error) {
                console.warn("Course fire relay failed:", error);  // pdis-bridge
            }
        }
        return result;
    },
});

patch(InternalNoteButton.prototype, {  // pdis-bridge
    async onClick() {
        const result = await super.onClick(...arguments);  // pdis-bridge
        this.noteHistory = this.noteHistory || [];  // pdis-bridge
        if (result && typeof result.inputNote !== "undefined") {  // pdis-bridge
            this.noteHistory.push({
                oldNote: result.oldNote,
                inputNote: result.inputNote,  // pdis-bridge
                at: Date.now(),
            });
        }
        return result;
    },
});
