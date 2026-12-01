// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { AvatarCard } from "@mail/core/web/avatar_card/avatar_card";
import { patch } from "@web/core/utils/patch";

patch(AvatarCard.prototype, {
    get planningRoles() {
        if (this.props.model !== "resource.resource" || !this.resource) {
            return [];
        }
        return this.resource.role_ids || [];
    },

    get hasFooter() {
        return super.hasFooter || this.planningRoles.length > 0;
    },

    isDefaultPlanningRole(role) {
        if (!this.resource || this.planningRoles.length <= 1) {
            return false;
        }
        return Boolean(this.resource.default_role_id && this.resource.default_role_id.id === role.id);
    },
});
