// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { CompleteCohortArchParser } from "./cohort_arch_parser";
import { CompleteCohortController } from "./cohort_controller";
import { CompleteCohortModel } from "./cohort_model";
import { CompleteCohortRenderer } from "./cohort_renderer";
import "./cohort_sample_mock";

export const completeCohortView = {
    type: "cohort",
    Controller: CompleteCohortController,
    Renderer: CompleteCohortRenderer,
    Model: CompleteCohortModel,
    ArchParser: CompleteCohortArchParser,
    searchMenuTypes: ["filter", "favorite"],

    props: (genericProps, view) => {
        const { arch, fields, resModel } = genericProps;
        const parser = new view.ArchParser();
        const archInfo = parser.parse(arch, fields);
        const modelParams = {
            resModel,
            fields,
            ...archInfo,
        };
        return {
            ...genericProps,
            modelParams,
            Model: view.Model,
            Renderer: view.Renderer,
        };
    },
};

registry.category("views").add("cohort", completeCohortView, { force: true });
