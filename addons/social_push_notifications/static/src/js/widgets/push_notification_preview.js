// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

import { PushNotificationRequest } from "../push_notification_request";

export class PushNotificationPreviewDialog extends Component {
    static template = "social_push_notifications.PushNotificationPreviewDialog";
    static components = { Dialog, PushNotificationRequest };

    props = useProps({
        close: t.function(),
        title: t.string().optional(""),
        body: t.string().optional(''),
        iconUrl: t.string().optional(""),
    });

    onRequestAllow() {
        this.props.close();
    }

    onRequestClose() {
        this.props.close();
    }
}

export class PushNotificationRequestPreviewButton extends Component {
    static template = 'social_push_notifications.PushNotificationRequestPreviewButton';

    props = useProps(standardWidgetProps);

    setup() {
        this.dialog = useService("dialog");
    }

    onPreview() {
        const data = this.props.record?.data || {};
        const icon = data.notification_request_icon;
        let iconUrl = "";
        if (typeof icon === "string" && icon) {
            iconUrl = icon.startsWith("data:") ? icon : `data:image/png;base64,${icon}`;
        }
        this.dialog.add(PushNotificationPreviewDialog, {
            props: {
                title: data.notification_request_title || "",
                body: data.notification_request_body || "",
                iconUrl,
            },
        });
    }
}

const pushNotificationRequestPreviewButton = {
    component: PushNotificationRequestPreviewButton
};
export { pushNotificationRequestPreviewButton };

registry
    .category("view_widgets")
    .add("push_notification_request_preview_button", pushNotificationRequestPreviewButton);
