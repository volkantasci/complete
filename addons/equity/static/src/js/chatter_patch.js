// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { Composer } from "@mail/core/common/composer";

patch(Composer.prototype, {
    get equityInvitationAvailable() {
        const thread = this.thread || this.props.composer?.thread;
        return Boolean(thread && thread.model === "equity.transaction");
    },
});
