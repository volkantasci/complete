// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { registry } from "@web/core/registry";

// Backend-only service modules must not be started inside the lightweight
// subcontracting portal bundle, where their dependencies are not loaded.
const serviceRegistry = registry.category("services");
const backendOnlyServices = ["studio", "studio_legacy", "spreadsheet"];
for (const serviceName of backendOnlyServices) {
    if (serviceRegistry.contains(serviceName)) {
        serviceRegistry.remove(serviceName);
    }
}
