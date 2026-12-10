// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { PublicCollaborativeSpreadsheet } from "@spreadsheet_edition/bundle/public_spreadsheet/public_collaborative_spreadsheet";
import { patch } from "@web/core/utils/patch";
import { wrapRestrictedOdooFormulas } from "../bundle/external_share_guard";

// Public spreadsheet access is always externally shared; disable live Odoo query formulas.
wrapRestrictedOdooFormulas();

patch(PublicCollaborativeSpreadsheet.prototype, {
    setup() {
        wrapRestrictedOdooFormulas();
        super.setup();
    },
});
