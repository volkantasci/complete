// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, signal, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

function encodeFileBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
            const text = String(reader.result || "");
            resolve(text.includes(",") ? text.split(",")[1] : text);
        };
        reader.onerror = () => reject(reader.error || new Error("File read failed"));
        reader.readAsDataURL(file);
    });
}

export class CompleteApprovalAttachWidget extends Component {
    static template = "approvals.ApprovalAttachWidget";

    props = useProps(standardWidgetProps);
    fileInput = signal(null);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.mailStore = useService("mail.store");
        this.state = proxy({ uploading: false });
    }

    get buttonClass() {
        const data = this.props.record?.data || {};
        const needsDoc =
            data.request_status === "new" &&
            data.requirer_document === "required" &&
            !(data.attachment_number > 0);
        const variant = needsDoc ? "btn-primary" : "btn-secondary";
        return `btn ${variant} o_approvals_attach_btn`;
    }

    async onClickTrigger() {
        const record = this.props.record;
        if (!record || this.state.uploading) {
            return;
        }
        if (!record.resId || record.dirty) {
            const saved = await record.save();
            if (!saved) {
                return;
            }
        }
        const inputEl = this.fileInput();
        if (inputEl) {
            inputEl.click();
        }
    }

    async onFilesSelected(ev) {
        const inputEl = ev.target;
        const selected = Array.from(inputEl?.files || []);
        if (!selected.length) {
            return;
        }
        const record = this.props.record;
        if (!record || !record.resId) {
            inputEl.value = "";
            return;
        }
        this.state.uploading = true;
        try {
            const payloads = await Promise.all(
                selected.map(async (file) => ({
                    name: file.name,
                    datas: await encodeFileBase64(file),
                    mimetype: file.type || undefined,
                }))
            );
            await this.orm.call("approval.request", "action_attach_files", [
                [record.resId],
                payloads,
            ]);
            await record.load();
            try {
                const thread = this.mailStore?.Thread?.get({
                    model: "approval.request",
                    id: record.resId,
                });
                if (thread && typeof thread.fetchData === "function") {
                    await thread.fetchData(["attachments"]);
                }
            } catch {
                // Ignore if thread preview store is not mounted
            }
            record.model?.bus?.trigger("update");
            this.notification.add(
                selected.length === 1
                    ? _t("Document attached to this request.")
                    : _t("%(count)s documents attached to this request.", {
                          count: selected.length,
                      }),
                { type: "success" }
            );
        } catch (err) {
            const msg =
                err?.data?.message ||
                err?.message ||
                _t("Could not upload the selected document.");
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.uploading = false;
            if (inputEl) {
                inputEl.value = "";
            }
        }
    }
}

export const completeApprovalAttachWidget = {
    component: CompleteApprovalAttachWidget,
};

registry.category("view_widgets").add("approvals_attach_document", completeApprovalAttachWidget);
