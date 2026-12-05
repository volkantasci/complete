/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

/**
 * Extend Discuss Thread model in public & backend assets with social livechat fields
 * serialized by `discuss.channel._store_channel_fields()`.
 */
patch(Thread.prototype, {
    setup() {
        super.setup(...arguments);
        this.livechat_social_account_id = false;
        this.social_account_name = "";
        this.social_account_image_url = "";
        this.social_account_media_image_url = "";
    },

    get isSocialLivechat() {
        return !!this.livechat_social_account_id;
    },

    get avatarUrl() {
        if (this.isSocialLivechat && this.social_account_image_url) {
            return this.social_account_image_url;
        }
        return super.avatarUrl;
    },
});
