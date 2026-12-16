// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, signal, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const IMAGE_MIMETYPES = ["image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"];

function readAsBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
            const text = String(reader.result || "");
            resolve(text.includes(",") ? text.split(",")[1] : text);
        };
        reader.onerror = () => reject(reader.error || new Error("read failed"));
        reader.readAsDataURL(file);
    });
}

export class PlanningSlotPhotosWidget extends Component {
    static template = "planning_field_service_worksheet.PhotosWidget";
    props = useProps(standardWidgetProps);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.photos = signal([]);
        this.uploading = signal(false);
        this.showGallery = signal(false);
        onWillStart(() => this.refreshPhotos());
    }

    get slotId() {
        return this.props.record?.resId;
    }

    get isVisible() {
        const state = this.props.record?.data?.state;
        return Boolean(this.slotId) && (state === "3_in_progress" || state === "4_completed");
    }

    get photoCount() {
        return this.photos().length;
    }

    async refreshPhotos() {
        if (!this.slotId) {
            this.photos.set([]);
            return;
        }
        const rows = await this.orm.searchRead(
            "ir.attachment",
            [
                ["res_model", "=", "planning.slot"],
                ["res_id", "=", this.slotId],
                ["mimetype", "in", IMAGE_MIMETYPES],
            ],
            ["id", "name", "mimetype"]
        );
        this.photos.set(rows);
    }

    async openGallery() {
        this.showGallery.set(true);
    }

    closeGallery() {
        this.showGallery.set(false);
    }

    async onFilesSelected(ev) {
        const files = Array.from(ev.target?.files || []);
        ev.target.value = "";
        if (!files.length || !this.slotId) {
            return;
        }
        this.uploading.set(true);
        try {
            for (const file of files) {
                const raw = await readAsBase64(file);
                await this.orm.create("ir.attachment", [
                    {
                        name: file.name || "photo.png",
                        raw,
                        mimetype: file.type || "image/png",
                        res_model: "planning.slot",
                        res_id: this.slotId,
                    },
                ]);
            }
            await this.refreshPhotos();
            await this.props.record.load();
            this.notification.add(
                files.length === 1
                    ? _t("Photo added to the intervention.")
                    : _t("%s photos added to the intervention.", files.length),
                { type: "success" }
            );
        } catch (err) {
            this.notification.add(err?.message || _t("Could not upload the photo."), {
                type: "danger",
            });
        } finally {
            this.uploading.set(false);
        }
    }

    photoUrl(photoId) {
        return `/web/image/ir.attachment/${photoId}/datas`;
    }
}

export const planningSlotPhotosWidget =
    // registered view widget for intervention photos
    {
        component: PlanningSlotPhotosWidget, // slot photos widget
    };

registry
    .category("view_widgets")
    .add("planning_slot_photos_widget", planningSlotPhotosWidget);
