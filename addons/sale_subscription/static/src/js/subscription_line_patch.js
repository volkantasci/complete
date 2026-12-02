// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { SectionAndNoteListRenderer } from "@account/components/section_and_note_fields_backend/section_and_note_fields_backend";

patch(SectionAndNoteListRenderer.prototype, {
    isSectionOrNote(record = null) {
        const rec = record || this.props.record;
        if (rec && rec.data && rec.data.display_type === "subscription_discount") {
            return true;
        }
        return super.isSectionOrNote(record);
    },

    getRowClass(record) {
        let cls = super.getRowClass(record);
        if (record && record.data && record.data.display_type === "subscription_discount") {
            cls += " o_subscription_discount_row fst-italic text-muted";
        }
        return cls;
    },
});
