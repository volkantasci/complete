// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { Field } from "@web/views/fields/field";
import { M2OCellWithExtraFields } from "@account/components/m2o_cell_with_extra_fields/m2o_cell_with_extra_fields";

patch(M2OCellWithExtraFields, {
    components: {
        ...M2OCellWithExtraFields.components,
        Field,
    },
});

patch(M2OCellWithExtraFields.prototype, {
    get showIntrastatDetails() {
        const record = this.props.record;
        if (!record || !record.data || !("intrastat_transaction_id" in record.data)) {
            return false;
        }
        return !["line_section", "line_subsection", "line_note"].includes(record.data.display_type);
    },
});
