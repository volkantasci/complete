// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

class PushNotificationRequest extends Component {
    static template = 'social_push_notifications.PushNotificationRequest';

    props = useProps({
        title: t.string().optional(""),
        body: t.string().optional(''),
        iconUrl: t.string().optional(""),
        onAllow: t.function().optional(),
        onClose: t.function().optional(),
    });

    state = proxy({ requesting: false, error: "" });

    get displayTitle() {
        return this.props.title || _t("Stay informed");
    }

    get displayBody() {
        return (
            this.props.body ||
            _t("Allow browser notifications to hear about new content right away.")
        );
    }

    async onAllow() {
        if (this.state.requesting) {
            return;
        }
        this.state.requesting = true;
        this.state.error = "";
        try {
            if (this.props.onAllow) {
                await this.props.onAllow();
            }
            this.close();
        } catch (error) {
            this.state.error = error?.message || _t("Notifications could not be enabled.");
        } finally {
            this.state.requesting = false;
        }
    }

    onDismiss() {
        this.close();
    }

    close() {
        if (this.props.onClose) {
            this.props.onClose();
        }
    }
}

export { PushNotificationRequest };
