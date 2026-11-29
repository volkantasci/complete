// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { parseCompleteGridArch } from "./grid_arch_parser";
import { CompleteGridController } from "./grid_controller";

export const completeGridView = {
    type: "grid",
    display_name: "Grid",
    icon: "grid_view",
    multiRecord: true,
    searchMenuTypes: ["filter", "groupBy", "favorite"],
    Controller: CompleteGridController,

    props: (genericProps) => {
        const { arch, fields } = genericProps;
        return {
            ...genericProps,
            archInfo: parseCompleteGridArch(arch, fields),
        };
    },
};

registry.category("views").add("grid", completeGridView);
