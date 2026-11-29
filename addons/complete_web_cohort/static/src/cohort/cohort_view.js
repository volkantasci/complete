// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { parseCompleteCohortArch } from "./cohort_arch_parser";
import { CompleteCohortController } from "./cohort_controller";

export const completeCohortView = {
    type: "cohort",
    display_name: "Cohort",
    icon: "view_column",
    multiRecord: true,
    searchMenuTypes: ["filter", "favorite"],
    Controller: CompleteCohortController,

    props: (genericProps) => {
        const { arch, fields } = genericProps;
        return {
            ...genericProps,
            archInfo: parseCompleteCohortArch(arch, fields),
        };
    },
};

registry.category("views").add("cohort", completeCohortView);
