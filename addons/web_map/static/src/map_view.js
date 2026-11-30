// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { CompleteMapArchParser } from "./map_arch_parser";
import { CompleteMapController } from "./map_controller";

export const completeMapView = {
    type: "map",
    Controller: CompleteMapController,
    ArchParser: CompleteMapArchParser,
    searchMenuTypes: ["filter", "groupBy", "favorite"],

    props: (genericProps, view) => {
        const { arch, fields } = genericProps;
        const parser = new view.ArchParser();
        const archInfo = parser.parse(arch, fields);
        return {
            ...genericProps,
            archInfo,
        };
    },
};

registry.category("views").add("map", completeMapView, { force: true });
