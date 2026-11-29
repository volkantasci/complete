// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { parseCompleteMapArch } from "./map_arch_parser";
import { CompleteMapController } from "./map_controller";

export const completeMapView = {
    type: "map",
    display_name: "Map",
    icon: "map",
    multiRecord: true,
    searchMenuTypes: ["filter", "favorite"],
    Controller: CompleteMapController,

    props: (genericProps) => {
        const { arch, fields } = genericProps;
        return {
            ...genericProps,
            archInfo: parseCompleteMapArch(arch, fields),
        };
    },
};

registry.category("views").add("map", completeMapView);
