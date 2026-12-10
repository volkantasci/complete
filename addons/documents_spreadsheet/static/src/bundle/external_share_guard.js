// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";

const { EvaluationError, EvaluationPlugin, registries } = oSpreadsheet;
const { evaluationPluginRegistry, functionRegistry } = registries;

const PERMITTED_EXTERNAL_ODOO_FNS = new Set([
    "ODOO.LIST",
    "ODOO.LIST.HEADER",
    "ODOO.LIST.VALUE",
]);
const WRAPPED_MARKER = Symbol("completeExternalShareGuard");

export function wrapRestrictedOdooFormulas() {
    for (const fnName of functionRegistry.getKeys()) {
        if (PERMITTED_EXTERNAL_ODOO_FNS.has(fnName)) {
            continue;
        }
        const entry = functionRegistry.get(fnName);
        if (!entry || entry.category !== "Odoo") {
            continue;
        }
        if (entry[WRAPPED_MARKER]) {
            continue;
        }
        for (const methodKey of ["compute", "computeArray"]) {
            if (typeof entry[methodKey] !== "function") {
                continue;
            }
            const originalFn = entry[methodKey];
            entry[methodKey] = function guardedOdooFormula(...args) {
                if (
                    this &&
                    this.getters &&
                    typeof this.getters.isSpreadsheetExternallyShared === "function" &&
                    this.getters.isSpreadsheetExternallyShared()
                ) {
                    throw new EvaluationError(
                        _t("This Odoo live formula is unavailable while external sharing is active.")
                    );
                }
                return originalFn.apply(this, args);
            };
        }
        entry[WRAPPED_MARKER] = true;
    }
}

export class ExternalShareFormulaGuardPlugin extends EvaluationPlugin {
    static getters = ["isSpreadsheetExternallyShared"];

    constructor(config) {
        super(config);
        const custom = (config && config.custom) || {};
        this._externallyShared = Boolean(custom.isSharedExternally);
        wrapRestrictedOdooFormulas();
    }

    handle(cmd) {
        if (cmd.type === "SET_EXTERNAL_SHARE_STATE") {
            this._externallyShared = Boolean(cmd.isSharedExternally);
            wrapRestrictedOdooFormulas();
        }
    }

    isSpreadsheetExternallyShared() {
        return this._externallyShared;
    }
}

wrapRestrictedOdooFormulas();
if (!evaluationPluginRegistry.contains("documents_external_share_guard")) {
    evaluationPluginRegistry.add("documents_external_share_guard", ExternalShareFormulaGuardPlugin);
}
