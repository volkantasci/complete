// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";

export class ReferralKanbanRenderer extends KanbanRenderer {
    static template = "hr_referral.KanbanRenderer";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.referralState = proxy({
            background: false,
            showGrass: true,
        });
        onWillStart(async () => {
            const data = await this.orm.call("res.company", "get_referral_background_data", []);
            this.referralState.background = data.background || false;
            this.referralState.showGrass = data.show_grass !== false;
        });
    }
}

export const referralKanbanView = {
    ...kanbanView,
    Renderer: ReferralKanbanRenderer,
};

registry.category("views").add("referral_kanban", referralKanbanView);
