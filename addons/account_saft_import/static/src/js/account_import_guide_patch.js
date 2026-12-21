// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { AccountImportGuide } from "@account_base_import/components/account_import_guide";

patch(AccountImportGuide.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.saftState = proxy({ available: false });
        onWillStart(async () => {
            this.saftState.available = await this.orm.call(
                "res.company",
                "is_saft_import_available",
                [this.companyId],
                { context: { allowed_company_ids: [this.companyId] } }
            );
        });
    },
    async onImportSaft() {
        await this.action.doAction("account_saft_import.open_saft_import_wizard");
    },
});
