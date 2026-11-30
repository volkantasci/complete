// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { GridArchParser } from "./grid_arch_parser";
import { GridController } from "./grid_controller";
import { GridModel } from "./grid_model";
import { GridRenderer } from "./grid_renderer";

export const gridView = {
    type: "grid",
    searchMenuTypes: ["filter", "groupBy", "favorite"],
    ArchParser: GridArchParser,
    Controller: GridController,
    Model: GridModel,
    Renderer: GridRenderer,
    props(genericProps, view) {
        const { arch, relatedModels, resModel } = genericProps;
        const archInfo = new view.ArchParser().parse(arch, relatedModels, resModel);
        return {
            ...genericProps,
            archInfo,
        };
    },
};

registry.category("views").add("grid", gridView);
