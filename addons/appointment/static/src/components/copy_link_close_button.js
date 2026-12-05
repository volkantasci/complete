// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class AppointmentCopyLinkCloseButton extends Component {
    static template = "appointment.AppointmentCopyLinkCloseButton";
    props = useProps(standardWidgetProps);

    setup() {
        this.notification = useService("notification");
        this.action = useService("action");
    }

    get isDisabled() {
        return Boolean(this.props.record?.data?.disable_save_button);
    }

    async onClickCopyAndClose() {
        const record = this.props.record;
        if (!record || this.isDisabled) {
            return;
        }
        const saved = await record.save();
        if (!saved) {
            return;
        }
        const bookUrl = record.data.book_url || "";
        if (bookUrl) {
            try {
                await browser.navigator.clipboard.writeText(bookUrl);
            } catch {
                // Clipboard API may be unavailable in non-HTTPS contexts
            }
            this.notification.add(_t("Link copied to clipboard!"), { type: "success" });
        }
        if (this.env.dialogData?.close) {
            this.env.dialogData.close();
        } else {
            this.action.doAction({ type: "ir.actions.act_window_close" });
        }
    }
}

export const appointmentCopyLinkCloseWidget = {
    component: AppointmentCopyLinkCloseButton,
};

registry.category("view_widgets").add("appointment_copy_link_close", appointmentCopyLinkCloseWidget);
