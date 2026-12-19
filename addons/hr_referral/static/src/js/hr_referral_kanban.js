// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";

function imageDataUrl(payload) {
    if (!payload) {
        return "";
    }
    if (payload.startsWith("data:")) {
        return payload;
    }
    const compact = payload.replace(/\s+/g, "");
    let mime = "image/png";
    if (compact.startsWith("PHN2Zy") || compact.startsWith("PD94bWwg")) {
        mime = "image/svg+xml";
    } else if (compact.startsWith("/9j/")) {
        mime = "image/jpeg";
    } else if (compact.startsWith("R0lGOD")) {
        mime = "image/gif";
    } else if (compact.startsWith("UklGR")) {
        mime = "image/webp";
    }
    return `data:${mime};base64,${payload}`;
}

export class ReferralKanbanRenderer
    extends KanbanRenderer {
    static template = "hr_referral" + ".KanbanRenderer";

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

    get backgroundStyle() {
        const background = this.referralState.background;
        if (!background) {
            return "";
        }
        return `background-image: url('${imageDataUrl(background)}')`;
    }
}

export const referralKanbanView = {
    ...kanbanView,
    Renderer: ReferralKanbanRenderer, // container-scoped referral canvas
};

registry.category("views").add("referral_kanban", referralKanbanView);
