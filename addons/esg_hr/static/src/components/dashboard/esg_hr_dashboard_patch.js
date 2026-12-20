// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { EsgDashboard } from "@esg/components/dashboard/esg_dashboard";
import { EsgHrSexParityBox } from "./esg_hr_sex_parity_box";

patch(EsgDashboard, {
    components: {
        ...EsgDashboard.components,
        EsgHrSexParityBox,
    },
});
